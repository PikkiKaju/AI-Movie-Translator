import torch
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
)

from .config import CEFR_MODEL_ID, HF_TOKEN


class CEFRClassifier:
    """Classify English texts into CEFR levels (A1-C2)."""

    def __init__(
        self,
        model_id: str | None = None,
        token: str | None = None,
        batch_size: int = 16,
    ):
        if batch_size < 1:
            raise ValueError("batch_size must be positive")

        # Configuration
        self.model_id = model_id if model_id is not None else CEFR_MODEL_ID
        if not self.model_id:
            raise ValueError("Set CEFR_MODEL_ID or provide a classifier model ID.")
        self.token = token if token is not None else HF_TOKEN
        self.batch_size = batch_size

        # Use GPU when available, otherwise fall back to CPU.
        self.device = torch.device(
            "cuda" if torch.cuda.is_available() else "cpu"
        )

        # Load tokenizer
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_id,
            token=self.token,
        )

        # Load fine-tuned model CEFR-BERT
        self.model = AutoModelForSequenceClassification.from_pretrained(
            self.model_id,
            token=self.token,
        )

        self.model.to(self.device)
        self.model.eval()

    def classify(self, text: str) -> dict:
        """Classify a single sentence."""
        return self.classify_batch([text])[0]

    def classify_batch(self, texts: list[str]) -> list[dict]:
        """Classify multiple sentences."""

        # Validate input texts.
        if not isinstance(texts, list):
            raise TypeError("texts must be a list")
        if not texts:
            return []
        if any(
            not isinstance(text, str) or not text.strip()
            for text in texts
        ):
            raise ValueError("All texts must be non-empty strings")
        
        results = []

        # Split texts into batches to limit memory usage.
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]

            # Tokenization
            inputs = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=128,
                return_tensors="pt",
            ).to(self.device)

             # Run inference
            with torch.inference_mode():
                outputs = self.model(**inputs)

                probabilities = torch.softmax(
                    outputs.logits.float(),
                    dim=-1,
                )

            # Select the most likely CEFR level for each text.
            confidences, predicted_ids = probabilities.max(dim=-1)

            # Convert predictions to CEFR labels
            for class_id, confidence in zip(
                predicted_ids.cpu().tolist(),
                confidences.cpu().tolist(),
            ):
                results.append({
                    "level": self.model.config.id2label[class_id],
                    "confidence": confidence,
                })

        return results

        
