"""Manual live search. Run tests/test_retrieval.py with pytest for offline checks."""


def main():
    from app.rag.knowledge_base import knowledge_base

    result = knowledge_base.search("What happens when I request a refund?")
    print("RAG SEARCH RESULTS")
    for item in result["results"]:
        print("SOURCE:", item["source"])
        print("SCORE:", item["score"])
        print(item["content"])


if __name__ == "__main__":
    main()
