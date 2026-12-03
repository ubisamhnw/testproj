from apiserver.rag.retriever import InMemoryRetriever


def test_returns_documents_for_related_question():
    retriever = InMemoryRetriever()

    documents = retriever.search("RAG 검색 증강 생성이 뭐야")

    assert len(documents) >= 1
    for document in documents:
        assert document.id
        assert document.title
        assert document.content


def test_returns_empty_for_unrelated_question():
    retriever = InMemoryRetriever()

    assert retriever.search("zzqxj wvvk") == []


def test_k_limits_result_count():
    retriever = InMemoryRetriever()

    documents = retriever.search("RAG 검색 생성 문서 LLM", k=1)

    assert len(documents) == 1


def test_same_question_returns_same_order():
    retriever = InMemoryRetriever()
    question = "RAG 검색 증강 생성 LLM 문서"

    first = [d.id for d in retriever.search(question, k=5)]
    second = [d.id for d in retriever.search(question, k=5)]

    assert first == second


def test_blank_question_returns_empty():
    retriever = InMemoryRetriever()

    assert retriever.search("   ") == []
