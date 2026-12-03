import re
from typing import Protocol

from apiserver.rag.schemas import Document

DEFAULT_TOP_K = 3

_TOKEN_PATTERN = re.compile(r"[0-9A-Za-z가-힣]+")

SEED_DOCUMENTS: tuple[Document, ...] = (
    Document(
        id="doc-rag-intro",
        title="RAG란 무엇인가",
        content=(
            "RAG(검색 증강 생성)는 LLM이 답변을 만들기 전에 관련 문서를 검색해 "
            "그 내용을 근거로 사용하도록 하는 방식이다. 검색 단계와 생성 단계로 이루어진다."
        ),
    ),
    Document(
        id="doc-retrieval",
        title="검색 단계",
        content=(
            "검색 단계는 사용자의 질문과 관련된 문서를 문서 저장소에서 찾아온다. "
            "벡터 검색이나 키워드 검색을 사용할 수 있으며 검색 결과의 품질이 답변 품질을 좌우한다."
        ),
    ),
    Document(
        id="doc-generation",
        title="생성 단계",
        content=(
            "생성 단계에서 LLM은 검색된 문서와 대화 이력을 입력 맥락으로 받아 답변을 생성한다. "
            "답변은 토큰 단위로 스트리밍할 수 있다."
        ),
    ),
    Document(
        id="doc-langgraph",
        title="LangGraph로 RAG 흐름 구성하기",
        content=(
            "LangGraph는 노드와 엣지로 LLM 작업 흐름을 그래프로 표현한다. "
            "검색 노드와 생성 노드를 이어 RAG 흐름을 만들고 체크포인터로 대화 상태를 유지한다."
        ),
    ),
)


def _tokenize(text: str) -> set[str]:
    return {token.lower() for token in _TOKEN_PATTERN.findall(text)}


class Retriever(Protocol):
    def search(self, query: str, k: int = DEFAULT_TOP_K) -> list[Document]: ...


class InMemoryRetriever:
    """시드 문서를 단어 겹침 점수로 정렬하는 임시 검색기. 점수가 0인 문서는 제외한다."""

    def __init__(self, documents: tuple[Document, ...] = SEED_DOCUMENTS) -> None:
        self._documents = documents

    def search(self, query: str, k: int = DEFAULT_TOP_K) -> list[Document]:
        query_tokens = _tokenize(query)
        if not query_tokens or k <= 0:
            return []

        scored: list[tuple[int, int, Document]] = []
        for index, document in enumerate(self._documents):
            doc_tokens = _tokenize(f"{document.title} {document.content}")
            score = len(query_tokens & doc_tokens)
            if score > 0:
                scored.append((score, index, document))

        # 점수 내림차순, 같은 점수는 원래 순서를 유지해 결과를 결정적으로 만든다.
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [document for _, _, document in scored[:k]]
