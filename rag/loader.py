# [RAG-LOADER] B담당. F-2(용어사전), F-5(표준계약서 비교), F-7(법조항Q&A)이 전부 이 벡터DB를 씀. A는 이 파일 건드리지 않음.

import os

from langchain_community.document_loaders import DirectoryLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS

DOCS_DIR = os.path.join("data", "docs")
INDEX_DIR = "faiss_index"
EMBEDDING_MODEL_NAME = "jhgan/ko-sroberta-multitask"

# 개발 허브 연동 규칙: metadata["category"]는 law/glossary/standard 세 값으로만 통일한다.
# data/docs의 실제 폴더명(cases, guarantee, contract_template 등)은 이 매핑을 통해 변환한다.
CATEGORY_MAPPING = {
    "law": "law",
    "cases": "law",
    "guarantee": "law",
    "glossary": "glossary",
    "contract_template": "standard",
    "standard": "standard",
}


def load_documents_by_category(docs_dir: str = DOCS_DIR) -> list:
    """docs_dir 하위 폴더를 순회하며 .md 파일을 로드한다.

    metadata["category"] : CATEGORY_MAPPING으로 변환한 표준 카테고리(law/glossary/standard)
    metadata["source_category"] : 원래 폴더명(cases, guarantee, contract_template 등) 보존
    CATEGORY_MAPPING에 없는 폴더는 임의로 태깅하지 않고 경고 후 제외한다.
    """
    documents = []

    for folder_name in sorted(os.listdir(docs_dir)):
        category_path = os.path.join(docs_dir, folder_name)
        if not os.path.isdir(category_path):
            continue

        # 매핑되지 않은 폴더는 카테고리를 임의로 정하지 않고 건너뛴다
        if folder_name not in CATEGORY_MAPPING:
            print(f"[WARN] CATEGORY_MAPPING에 없는 폴더라 제외합니다: {folder_name}")
            continue

        # 카테고리 폴더 안의 .md 파일을 모두 로드 (인코딩 명시)
        loader = DirectoryLoader(
            category_path,
            glob="**/*.md",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"},
        )
        category_docs = loader.load()

        # 표준 카테고리(law/glossary/standard)와 원래 폴더명을 함께 메타데이터에 기록
        for doc in category_docs:
            doc.metadata["category"] = CATEGORY_MAPPING[folder_name]
            doc.metadata["source_category"] = folder_name

        documents.extend(category_docs)

    return documents


def split_documents(documents: list) -> list:
    """긴 문서를 chunk_size=500, chunk_overlap=50 기준으로 잘게 분할한다.
    청크 단위로 임베딩해야 검색 정확도가 올라가기 때문.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
    )
    return splitter.split_documents(documents)


def build_vectorstore(docs_dir: str = DOCS_DIR, index_dir: str = INDEX_DIR, force_rebuild: bool = False) -> FAISS:
    """data/docs의 문서들로 FAISS 벡터DB를 구축(또는 기존 인덱스를 로드)하고 반환한다.

    force_rebuild=False이고 저장된 인덱스가 있으면 그대로 로드해서 재사용한다.
    (임베딩 계산은 비용이 크므로 매번 새로 만들지 않기 위함)
    """
    embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)

    if not force_rebuild and os.path.exists(index_dir):
        return FAISS.load_local(index_dir, embeddings, allow_dangerous_deserialization=True)

    # 1) 카테고리별 md 문서 로드
    documents = load_documents_by_category(docs_dir)

    # 2) 청크 분할
    chunks = split_documents(documents)

    # 3) 임베딩 후 FAISS 벡터DB 생성
    vectorstore = FAISS.from_documents(chunks, embeddings)

    # 4) 다음 실행부터 재사용할 수 있도록 로컬에 저장
    vectorstore.save_local(index_dir)

    return vectorstore


if __name__ == "__main__":
    # 카테고리 매핑이 바뀌었으므로 기존 인덱스를 폐기하고 새로 구축한다
    vs = build_vectorstore(force_rebuild=True)
    print(f"[OK] 벡터DB 구축 완료 (저장 위치: {INDEX_DIR})")

    # 표준 카테고리(law/glossary/standard) 별로 검색이 잘 되는지 확인
    for category in ["law", "glossary", "standard"]:
        print(f"\n=== category={category} 검색 결과 ===")
        results = vs.similarity_search(
            "임대차 계약",
            k=3,
            filter={"category": category},
        )
        for doc in results:
            print(
                f"category={doc.metadata.get('category')} | "
                f"source_category={doc.metadata.get('source_category')} | "
                f"source={doc.metadata.get('source')}"
            )
