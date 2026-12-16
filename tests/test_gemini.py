import os
import hashlib
import hmac
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


@pytest.fixture
def api_client(tmp_path):
    import backend.main as main_module
    from backend.database import Base, get_db

    engine = create_engine(
        f"sqlite:///{tmp_path / 'gemini-api-test.db'}",
        connect_args={'check_same_thread': False},
    )
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    main_module._rate.clear()
    main_module.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main_module.app) as client:
        yield client, main_module
    main_module.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _register(client):
    response = client.post(
        '/auth/register',
        json={'email': 'gemini-test@example.com', 'password': 'GeminiTestPassword123!'},
    )
    assert response.status_code == 200
    return response.json()['token']


def test_gemini_is_primary_and_can_initialize_without_openai(monkeypatch):
    import backend.agent as agent
    import langchain_google_genai
    import langgraph.prebuilt

    captured = {}

    class FakeGeminiChat:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    class FakeGraph:
        def invoke(self, state):
            return {'messages': [SimpleNamespace(name=None, content='Gemini test response')]}

    monkeypatch.setattr(agent, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(agent, 'GEMINI_API_KEY', 'non-secret-test-key')
    monkeypatch.setattr(agent, 'GEMINI_MODEL', 'gemini-3.5-flash-lite')
    monkeypatch.setattr(agent, 'OPENAI_API_KEY', '')
    monkeypatch.setattr(langchain_google_genai, 'ChatGoogleGenerativeAI', FakeGeminiChat)
    monkeypatch.setattr(langgraph.prebuilt, 'create_react_agent', lambda *args, **kwargs: FakeGraph())

    result = agent.answer('Give a brief greeting.')

    assert captured['model'] == 'gemini-3.5-flash-lite'
    assert captured['google_api_key'] == 'non-secret-test-key'
    assert result['answer'] == 'Gemini test response'
    assert result['provider'] == 'gemini'


def test_provider_errors_are_classified_without_returning_fake_answers(monkeypatch):
    import backend.agent as agent

    monkeypatch.setattr(agent, 'AI_PROVIDER', 'gemini')
    assert agent._provider_error(Exception('429 RESOURCE_EXHAUSTED quota exceeded')).code == 'quota_exceeded'
    assert agent._provider_error(Exception('API key not valid')).code == 'invalid_api_key'
    assert agent._provider_error(Exception('404 model not found')).code == 'model_unavailable'


def test_gemini_without_key_fails_even_if_openai_key_exists(monkeypatch):
    import backend.agent as agent

    monkeypatch.setattr(agent, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(agent, 'GEMINI_API_KEY', '')
    monkeypatch.setattr(agent, 'OPENAI_API_KEY', 'non-secret-openai-placeholder')

    with pytest.raises(agent.AIProviderError) as error:
        agent.answer('Do not return a fallback answer.')

    assert error.value.code == 'not_configured'
    assert 'GEMINI_API_KEY' in error.value.message


def test_capabilities_report_selected_gemini_provider(monkeypatch):
    import backend.agent as agent
    import backend.main as main_module

    monkeypatch.setattr(agent, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(agent, 'GEMINI_API_KEY', 'non-secret-test-key')
    monkeypatch.setattr(agent, 'GEMINI_MODEL', 'gemini-3.5-flash-lite')
    monkeypatch.setattr(agent, 'OPENAI_API_KEY', '')

    capabilities = main_module.capabilities()

    assert capabilities['ai_configured'] is True
    assert capabilities['ai_usable'] is True
    assert capabilities['ai_provider'] == 'gemini'
    assert capabilities['ai_model'] == 'gemini-3.5-flash-lite'
    assert capabilities['ai_status'] == 'ready'


def test_gemini_embeddings_do_not_require_openai(monkeypatch):
    import backend.rag as rag
    import langchain_google_genai

    captured = {}

    class FakeGeminiEmbeddings:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(rag, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(rag, 'GEMINI_API_KEY', 'non-secret-test-key')
    monkeypatch.setattr(rag, 'GEMINI_EMBEDDING_MODEL', 'gemini-embedding-001')
    monkeypatch.setattr(rag, 'OPENAI_API_KEY', '')
    monkeypatch.setattr(langchain_google_genai, 'GoogleGenerativeAIEmbeddings', FakeGeminiEmbeddings)

    embeddings = rag._embedding_client()

    assert isinstance(embeddings, FakeGeminiEmbeddings)
    assert captured == {
        'model': 'gemini-embedding-001',
        'google_api_key': 'non-secret-test-key',
    }


def test_gemini_document_ingestion_builds_signed_index_without_openai(tmp_path, monkeypatch):
    import backend.rag as rag
    import langchain_google_genai
    from langchain_core.documents import Document
    from langchain_community import document_loaders

    documents_root = tmp_path / 'documents'
    indexes_root = tmp_path / 'indexes'
    user_documents = documents_root / '501'
    user_documents.mkdir(parents=True)
    (user_documents / 'notes.txt').write_text('A travel document for Goa.', encoding='utf-8')
    monkeypatch.setattr(rag, 'DOC_ROOT', documents_root)
    monkeypatch.setattr(rag, 'INDEX_ROOT', indexes_root)
    monkeypatch.setattr(rag, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(rag, 'GEMINI_API_KEY', 'non-secret-test-key')
    monkeypatch.setattr(rag, 'GEMINI_EMBEDDING_MODEL', 'gemini-embedding-001')
    monkeypatch.setattr(rag, 'OPENAI_API_KEY', '')

    class FakeTextLoader:
        def __init__(self, path, encoding):
            self.path = path

        def load(self):
            return [Document(page_content='A travel document for Goa.', metadata={})]

    class FakeSplitter:
        def __init__(self, **kwargs):
            pass

        def split_documents(self, docs):
            return docs

    class FakeEmbeddings:
        def __init__(self, **kwargs):
            pass

        def embed_documents(self, texts):
            return [[0.1, 0.2] for _ in texts]

    class FakeStore:
        def save_local(self, path):
            Path(path, 'index.faiss').write_bytes(b'fake-faiss')
            Path(path, 'index.pkl').write_bytes(b'fake-pickle')

    class FakeFAISS:
        @staticmethod
        def from_embeddings(text_embeddings, embeddings, metadatas=None):
            assert text_embeddings[0][0] == 'A travel document for Goa.'
            assert metadatas[0]['owner_id'] == 501
            assert isinstance(embeddings, FakeEmbeddings)
            return FakeStore()

    monkeypatch.setattr(document_loaders, 'TextLoader', FakeTextLoader)
    monkeypatch.setattr(rag, '_components', lambda: (FakeFAISS, FakeSplitter))
    monkeypatch.setattr(langchain_google_genai, 'GoogleGenerativeAIEmbeddings', FakeEmbeddings)

    assert rag.ingest_user(501) == 1
    index = indexes_root / '501'
    assert (index / 'embedding.provider').read_text(encoding='utf-8') == 'gemini:gemini-embedding-001'
    assert (index / 'index.signature').read_text(encoding='ascii') == rag._index_signature(index)


def test_existing_openai_index_signature_remains_verifiable(tmp_path):
    import backend.rag as rag

    (tmp_path / 'index.faiss').write_bytes(b'legacy-faiss')
    (tmp_path / 'index.pkl').write_bytes(b'legacy-pickle')
    digest = hashlib.sha256()
    for filename in ('index.faiss', 'index.pkl'):
        digest.update(filename.encode('utf-8'))
        digest.update((tmp_path / filename).read_bytes())
    expected = hmac.new(
        rag.JWT_SECRET.encode('utf-8'), digest.digest(), hashlib.sha256,
    ).hexdigest()

    assert rag._index_signature(tmp_path) == expected


def test_retrieval_rejects_openai_index_after_switching_to_gemini(tmp_path, monkeypatch):
    import backend.rag as rag

    (tmp_path / 'index.faiss').write_bytes(b'legacy-faiss')
    (tmp_path / 'index.pkl').write_bytes(b'legacy-pickle')
    (tmp_path / 'embedding.provider').write_text('openai:text-embedding-3-small', encoding='utf-8')
    (tmp_path / 'index.signature').write_text(rag._index_signature(tmp_path), encoding='ascii')
    monkeypatch.setattr(rag, '_user_dir', lambda root, user_id: tmp_path)
    monkeypatch.setattr(rag, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(rag, 'GEMINI_API_KEY', 'non-secret-test-key')

    with pytest.raises(ValueError, match='Re-index the documents'):
        rag._retrieve_user_locked(123, 'trip notes')


def test_chat_endpoint_returns_provider_errors_explicitly(api_client, monkeypatch):
    import backend.main as main_module
    from backend.agent import AIProviderError

    client, _ = api_client
    token = _register(client)
    monkeypatch.setattr(
        main_module,
        'answer',
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AIProviderError('quota_exceeded', 'Gemini quota limit was reached.', 429)
        ),
    )

    response = client.post(
        '/agent/chat',
        headers={'Authorization': f'Bearer {token}'},
        json={'message': 'Plan a short trip.'},
    )

    assert response.status_code == 429
    assert response.json()['detail'] == 'Gemini quota limit was reached.'


def test_chat_endpoint_invokes_gemini_langgraph_path(api_client, monkeypatch):
    import backend.agent as agent
    import backend.main as main_module
    import langchain_google_genai
    import langgraph.prebuilt

    client, _ = api_client
    token = _register(client)

    class FakeGeminiChat:
        def __init__(self, **kwargs):
            assert kwargs['model'] == 'gemini-3.5-flash-lite'
            assert kwargs['google_api_key'] == 'non-secret-test-key'

    class FakeGraph:
        def invoke(self, state):
            return {'messages': [SimpleNamespace(name=None, content='Generated by the Gemini test model.')]}

    monkeypatch.setattr(agent, 'AI_PROVIDER', 'gemini')
    monkeypatch.setattr(agent, 'GEMINI_API_KEY', 'non-secret-test-key')
    monkeypatch.setattr(agent, 'GEMINI_MODEL', 'gemini-3.5-flash-lite')
    monkeypatch.setattr(agent, 'OPENAI_API_KEY', '')
    monkeypatch.setattr(langchain_google_genai, 'ChatGoogleGenerativeAI', FakeGeminiChat)
    monkeypatch.setattr(langgraph.prebuilt, 'create_react_agent', lambda *args, **kwargs: FakeGraph())

    response = client.post(
        '/agent/chat',
        headers={'Authorization': f'Bearer {token}'},
        json={'message': 'Say hello.'},
    )

    assert response.status_code == 200
    assert response.json()['provider'] == 'gemini'
    assert response.json()['model'] == 'gemini-3.5-flash-lite'
    assert response.json()['execution_mode'] == 'langgraph_tool_agent'
    assert response.json()['answer'] == 'Generated by the Gemini test model.'


@pytest.mark.skipif(
    os.getenv('RUN_GEMINI_INTEGRATION_TESTS') != '1',
    reason='Set RUN_GEMINI_INTEGRATION_TESTS=1 to call Gemini through the FastAPI endpoint.',
)
def test_live_gemini_response_through_fastapi_endpoint(api_client):
    import backend.agent as agent

    if agent.AI_PROVIDER != 'gemini' or not agent.GEMINI_API_KEY:
        pytest.skip('Gemini is not the selected, configured provider.')

    client, _ = api_client
    token = _register(client)
    response = client.post(
        '/agent/chat',
        headers={'Authorization': f'Bearer {token}'},
        json={
            'message': 'Reply with exactly this token and no other text: ITINERA_GEMINI_LIVE_OK',
            'conversation_id': 'gemini-live-check',
        },
        timeout=120,
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload['provider'] == 'gemini'
    assert payload['model'] == agent.GEMINI_MODEL
    assert payload['execution_mode'] == 'langgraph_tool_agent'
    assert 'ITINERA_GEMINI_LIVE_OK' in payload['answer']
