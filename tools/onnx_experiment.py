"""Optional local FP32 experiment. Never imported by the application."""
from pathlib import Path
import argparse
from functools import lru_cache
import json
import os

ROOT = Path("tmp/step61/export")
INPUTS = ["input_ids", "attention_mask", "token_type_ids"]


def export():
    import torch
    from core import retriever

    class Graph(torch.nn.Module):
        def __init__(self, model, embedding):
            super().__init__()
            self.model = model
            self.embedding = embedding

        def forward(self, input_ids, attention_mask, token_type_ids):
            inputs = dict(input_ids=input_ids, attention_mask=attention_mask, token_type_ids=token_type_ids)
            if self.embedding:
                return torch.nn.functional.normalize(self.model(inputs)["sentence_embedding"], dim=1)
            return self.model(**inputs).logits[:, 0]

    ROOT.mkdir(parents=True, exist_ok=True)
    encoder = retriever.get_embedding_backend()
    reranker = retriever.get_reranker_backend()
    if not isinstance(reranker.default_activation_function, torch.nn.Identity):
        raise ValueError("Expected raw cross-encoder logits")
    for name, model, tokenizer, limit in [
        ("embedding", encoder, encoder.tokenizer, encoder.max_seq_length),
        ("reranker", reranker.model, reranker.tokenizer, reranker.tokenizer.model_max_length),
    ]:
        print(name, limit)
        tokenizer.backend_tokenizer.save(str(ROOT / f"{name}.json"))
        batch = tokenizer(["lease", "a longer example"], padding=True, return_tensors="pt")
        graph = Graph(model.cpu().float(), name == "embedding").eval()
        torch.onnx.export(graph, tuple(batch[k] for k in INPUTS), str(ROOT / f"{name}.onnx"),
                          opset_version=17, input_names=INPUTS, output_names=["result"],
                          dynamic_axes={**{k: {0: "batch", 1: "tokens"} for k in INPUTS},
                                        "result": {0: "batch"}})


class Runtime:
    device = "cpu"

    def __init__(self, name, limit):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(ROOT / f"{name}.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(ROOT / f"{name}.json"))
        self.tokenizer.enable_truncation(max_length=limit)
        self.tokenizer.enable_padding()

    def run(self, inputs):
        import numpy as np
        encoded = self.tokenizer.encode_batch(inputs)
        feed = {name: np.asarray([getattr(e, attr) for e in encoded], dtype=np.int64)
                for name, attr in zip(INPUTS, ("ids", "attention_mask", "type_ids"))}
        return self.session.run(None, feed)[0]

    def encode(self, texts, **kwargs):
        return self.run([text.strip() for text in texts])

    def predict(self, pairs, batch_size=4):
        import numpy as np
        pairs = [(a.strip(), b.strip()) for a, b in pairs]
        return np.concatenate([self.run(pairs[i:i+batch_size]) for i in range(0, len(pairs), batch_size)])


@lru_cache(maxsize=1)
def embedding():
    return Runtime("embedding", 256)


@lru_cache(maxsize=1)
def reranker():
    return Runtime("reranker", 512)


def install(backend):
    """Only used in dedicated, single-experiment processes."""
    from core.ingestion import index_builder
    backend.get_embedding_backend = index_builder.get_embedding_backend = embedding
    backend.get_reranker_backend = reranker
    return backend


def evaluate(output):
    import evaluation
    import onnxruntime
    from unittest.mock import patch

    load = evaluation.load_module
    with patch.object(evaluation, "load_module", lambda name, src: install(load(name, src))):
        evaluation.main(["--no-generate", "--top-k", "8", "--json-out", str(output)])
    # The standard evaluator records Torch package metadata even for the
    # experiment. Identify the actual inference engine in the result.
    report = json.loads(output.read_text(encoding="utf8"))
    report["config"].update(runtime="onnxruntime", precision="FP32", intra_op_threads=2,
                            onnxruntime=onnxruntime.__version__)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "evaluate", "audit"])
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "export":
        export()
    elif not args.output:
        parser.error("An output path is required")
    elif args.action == "evaluate":
        evaluate(args.output)
    else:
        from tools.audit_runtime import audit
        from core import retriever
        audit(install(retriever), args.output)
