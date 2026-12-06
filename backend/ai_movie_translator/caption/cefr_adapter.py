"""Adapt batched CEFR-BERT predictions to the simplifier's classifier contract."""

from collections.abc import Sequence
from importlib import import_module
from typing import Protocol, TypedDict, cast

from fastapi.concurrency import run_in_threadpool

from text_simplifier.simplifier import CEFRLevel


class ClassificationError(RuntimeError):
    """A classifier failure with a message suitable for caption job status."""


class _Prediction(TypedDict):
    level: str


class _Classifier(Protocol):
    def classify_batch(self, texts: list[str]) -> list[_Prediction]: ...


class CEFRBertClassifier:
    """Load one classifier on demand and reuse it for source cues and rewrites."""

    def __init__(self, model: str) -> None:
        self._model = model
        self._engine: _Classifier | None = None

    async def __call__(self, texts: Sequence[str]) -> list[CEFRLevel]:
        if not texts:
            return []
        return await run_in_threadpool(self._classify_batch, list(texts))

    def _classify_batch(self, texts: list[str]) -> list[CEFRLevel]:
        if self._engine is None:
            try:
                # Import the optional ML dependencies only when a job needs them.
                module = import_module("cefr_classifier.classifier")
                self._engine = cast(_Classifier, module.CEFRClassifier(model_id=self._model))
            except ModuleNotFoundError as error:
                raise ClassificationError(
                    "CEFR-BERT dependencies could not be loaded. Install the cefr-bert extra."
                ) from error
            except Exception as error:
                raise ClassificationError(
                    "Could not load CEFR-BERT. Check CEFR_MODEL_ID and access to the model."
                ) from error

        try:
            predictions = self._engine.classify_batch(texts)
        except Exception as error:
            raise ClassificationError(
                "CEFR-BERT could not classify the dialogue. Check the FastAPI log for details."
            ) from error

        if len(predictions) != len(texts):
            raise ClassificationError("CEFR-BERT must return one level per input.")

        try:
            return [CEFRLevel(prediction["level"].strip().upper()) for prediction in predictions]
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            raise ClassificationError("CEFR-BERT returned a label outside A1–C2.") from error
