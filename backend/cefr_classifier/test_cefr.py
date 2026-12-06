from cefr_classifier.classifier import CEFRClassifier


def main():
    print("Ładowanie CEFR-BERT...")

    classifier = CEFRClassifier()

    print("Model załadowany poprawnie.")
    print(f"Procesor: {classifier.device}")

    # Single sentence
    sentence = "Hello, how are you?"

    result = classifier.classify(sentence)

    print("\nPojedyńcza klasyfikacja:")
    print(f"Tekst: {sentence}")
    print(f"Wynik: {result}")

    # Multiple sentences
    sentences = [
        "Hello!",
        "I went to the cinema yesterday.",
        "Had I known earlier, I would have reconsidered.",
    ]

    results = classifier.classify_batch(sentences)

    print("\nKlasyfikacja batchowa:")

    for text, prediction in zip(sentences, results):
        print(f"{text} -> {prediction}")


if __name__ == "__main__":
    main()
