# [RAG-RETRIEVER] B담당. nodes.py의 get_guide, qa_node.py 둘 다에서 호출됨.

import os
import re
from typing import List, Optional

from rag.loader import build_vectorstore, DOCS_DIR, CATEGORY_MAPPING

# 근거 판단 임계치 (ADR-0005). FAISS 기본 similarity_search_with_score는
# 정규화되지 않은 L2 거리(값이 작을수록 유사)를 반환하므로, "이 값 이하이면 근거로 인정"
# 기준으로 사용한다. 실제 구축된 인덱스로 측정한 결과, 범위 안 질문(law/glossary/standard)은
# 약 90~114, 범위 밖 질문은 약 160 이상으로 나뉘어 그 중간값인 130으로 설정했다.
# ko-sroberta-multitask 임베딩 기준 경험적으로 정한 값이라 문서가 추가되면 재튜닝이 필요할 수 있다.
EVIDENCE_DISTANCE_THRESHOLD = 130

# 표준 카테고리 값 (loader.py의 CATEGORY_MAPPING과 동일하게 유지)
VALID_CATEGORIES = ("law", "glossary", "standard")

_vectorstore = None  # 지연 로딩 캐시 (매 호출마다 재구축하지 않기 위함)
_glossary_terms_cache: Optional[List[str]] = None  # find_glossary_terms용 용어 목록 캐시
_glossary_entries_cache: Optional[dict] = None  # search_glossary용 {용어: {definition, source}} 캐시


def _get_vectorstore():
    """벡터스토어를 최초 1회만 build_vectorstore()로 로드하고 이후엔 캐시를 재사용한다."""
    global _vectorstore
    if _vectorstore is None:
        _vectorstore = build_vectorstore()
    return _vectorstore


def _build_filter(category: Optional[str]) -> Optional[dict]:
    """category가 지정되면 메타데이터 필터 dict를 만들고, 없으면 None(전체 검색)을 반환한다."""
    if category is None:
        return None

    if category not in VALID_CATEGORIES:
        raise ValueError(f"유효하지 않은 category: {category}. 가능한 값: {VALID_CATEGORIES}")

    return {"category": category}


def search_relevant_docs(query: str, category: str = None, k: int = 3) -> str:
    """
    질의(query)와 유사한 문서를 FAISS 벡터DB에서 상위 k개 검색해 하나의 문자열로 반환한다.

    category가 law/glossary/standard 중 하나로 지정되면 해당 카테고리로 필터링하고,
    None이면 전체 카테고리에서 검색한다.
    """
    vectorstore = _get_vectorstore()
    metadata_filter = _build_filter(category)

    results = vectorstore.similarity_search(query, k=k, filter=metadata_filter)

    if not results:
        return ""

    # 검색된 문서들을 문단 구분(\n\n)으로 이어붙여 하나의 문자열로 반환
    return "\n\n".join(doc.page_content for doc in results)


def has_evidence(query: str, category: str) -> bool:
    """
    질의에 대한 검색 결과가 근거로 삼을 만큼 유사한지 확인한다 (ADR-0005).
    근거가 부족하면 qa_node.py가 답변을 보류하고 안내 문구로 대체하는 데 사용한다.

    similarity_search_with_score는 L2 거리를 반환하므로 값이 작을수록 더 유사하다.
    가장 유사한 결과의 거리가 임계치 이하일 때만 근거가 있다고 판단한다.
    """
    vectorstore = _get_vectorstore()
    metadata_filter = _build_filter(category)

    results = vectorstore.similarity_search_with_score(query, k=1, filter=metadata_filter)

    if not results:
        return False

    _, distance = results[0]
    return distance <= EVIDENCE_DISTANCE_THRESHOLD


def _load_glossary_terms() -> List[str]:
    """
    data/docs/glossary 폴더의 원본 md 파일에서 "## 용어명" 형식의 표제어를 직접 파싱해
    용어 목록을 만든다. 청크 분할 후에는 표제어가 잘려나갈 수 있어 벡터DB가 아닌
    원본 md에서 직접 추출한다.
    """
    terms = []

    for folder_name, mapped_category in CATEGORY_MAPPING.items():
        if mapped_category != "glossary":
            continue

        folder_path = os.path.join(DOCS_DIR, folder_name)
        if not os.path.isdir(folder_path):
            continue

        for filename in os.listdir(folder_path):
            if not filename.endswith(".md"):
                continue

            file_path = os.path.join(folder_path, filename)
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # "## 용어명" 형태의 마크다운 표제어를 용어로 추출
            terms.extend(re.findall(r"^##\s+(.+?)\s*$", content, flags=re.MULTILINE))

    # 긴 용어가 짧은 용어에 먼저 매칭되어 위치가 겹치는 걸 줄이기 위해 길이 내림차순 정렬
    return sorted(set(terms), key=len, reverse=True)


def _get_glossary_terms() -> List[str]:
    """용어 목록을 최초 1회만 로드하고 캐시를 재사용한다."""
    global _glossary_terms_cache
    if _glossary_terms_cache is None:
        _glossary_terms_cache = _load_glossary_terms()
    return _glossary_terms_cache


def find_glossary_terms(text: str) -> List[dict]:
    """
    입력 text 안에 용어사전 등재 용어가 포함돼 있으면 위치와 함께 찾아 반환한다.
    (F-2 용어사전 토글용, qa_node.py의 glossary_terms 필드 생성에 사용)

    반환 형식: [{"term": str, "start": int, "end": int}, ...]
    """
    matches = []
    already_covered = []  # 이미 매칭된 (start, end) 구간, 중복/겹침 매칭 방지용

    for term in _get_glossary_terms():
        start = 0
        while True:
            idx = text.find(term, start)
            if idx == -1:
                break

            end = idx + len(term)

            # 더 긴 용어가 이미 이 구간을 차지했으면 겹치는 짧은 용어는 건너뜀
            overlapped = any(idx < c_end and end > c_start for c_start, c_end in already_covered)
            if not overlapped:
                matches.append({"term": term, "start": idx, "end": end})
                already_covered.append((idx, end))

            start = idx + 1

    # 문서에 등장하는 순서대로 정렬해서 반환
    matches.sort(key=lambda m: m["start"])
    return matches


def _load_glossary_entries() -> dict:
    """
    data/docs/glossary 원본 md에서 "## 용어명 \n 정의 \n 출처: [...]" 블록을 파싱해
    {용어: {"definition": str, "source": str}} 형태의 사전을 만든다.
    """
    entries = {}

    for folder_name, mapped_category in CATEGORY_MAPPING.items():
        if mapped_category != "glossary":
            continue

        folder_path = os.path.join(DOCS_DIR, folder_name)
        if not os.path.isdir(folder_path):
            continue

        for filename in os.listdir(folder_path):
            if not filename.endswith(".md"):
                continue

            file_path = os.path.join(folder_path, filename)
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            # "## 용어명" 기준으로 섹션을 나눈다 (맨 앞 조각은 파일 제목이라 버림)
            sections = re.split(r"^##\s+", content, flags=re.MULTILINE)[1:]

            for section in sections:
                first_line, _, body = section.partition("\n")
                term = first_line.strip()
                if not term:
                    continue

                source_match = re.search(r"출처:\s*\[(.+?)\]", body)
                source = source_match.group(1) if source_match else ""

                # 정의 본문에서 출처 줄과 구분선(---)을 제거하고 정리
                definition = re.sub(r"출처:\s*\[.+?\]", "", body)
                definition = re.sub(r"^\s*---\s*$", "", definition, flags=re.MULTILINE).strip()

                entries[term] = {"definition": definition, "source": source}

    return entries


def _get_glossary_entries() -> dict:
    """용어-정의 사전을 최초 1회만 로드하고 캐시를 재사용한다."""
    global _glossary_entries_cache
    if _glossary_entries_cache is None:
        _glossary_entries_cache = _load_glossary_entries()
    return _glossary_entries_cache


def search_glossary(term: str) -> dict:
    """
    단일 용어의 정의와 출처를 반환한다 (F-2, main.py의 GET /terms/{term}용).

    용어사전 원본에 정확히 등재된 용어면 그 정의를 그대로 반환하고,
    등재되지 않은 표현(오타·유사 표현 등)이면 벡터 유사도로 가장 가까운
    glossary 청크를 찾아 대체 응답을 준다.
    """
    entries = _get_glossary_entries()

    if term in entries:
        entry = entries[term]
        references = [entry["source"]] if entry["source"] else []
        return {"term": term, "definition": entry["definition"], "references": references}

    vectorstore = _get_vectorstore()
    results = vectorstore.similarity_search(term, k=1, filter=_build_filter("glossary"))

    if not results:
        return {"term": term, "definition": "등록된 용어를 찾지 못했어요.", "references": []}

    # 청크가 여러 "## 용어" 섹션에 걸쳐 있을 수 있으므로 첫 구분선(---) 앞부분만 사용
    fallback_definition = results[0].page_content.split("---")[0].strip()

    return {
        "term": term,
        "definition": fallback_definition,
        "references": [],
    }
