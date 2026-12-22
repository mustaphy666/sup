"""Manually index policy documents using the configured Gemini account."""


def main():
    from app.rag.knowledge_base import knowledge_base

    result = knowledge_base.load_documents()
    print("SUPPORTFLOW KNOWLEDGE BASE")
    print(result)
    print("Knowledge base indexing complete.")


if __name__ == "__main__":
    main()
