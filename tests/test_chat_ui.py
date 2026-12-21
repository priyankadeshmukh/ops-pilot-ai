"""Exercise synthetic chat consent and reruns alongside local Week 1 analytics."""

from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from src.chat_model import ChatModel
from src.embeddings import OpenRouter
from src.troubleshooting import Turn


def test_chat_and_dashboard(monkeypatch: pytest.MonkeyPatch) -> None:
    """One explicit submit produces one turn, even across filter and mode reruns."""
    answer = Turn("Synthetic question", "answer", "Verified. [RB-AA A1]", validation="verified")
    submit = Mock(return_value=answer)
    monkeypatch.setattr("src.troubleshooting.ask", submit)
    monkeypatch.setattr(ChatModel, "configured", lambda: ChatModel("offline"))
    monkeypatch.setattr(OpenRouter, "configured", lambda: OpenRouter("demo/test", "offline"))
    app = AppTest.from_file("../app.py", default_timeout=12).run()
    assert not app.exception and len(app.metric) == 8
    assert any("read-only educational prototype for synthetic data" in w.value
               and "Independently verify" in w.value for w in app.warning)
    assert [t.label for t in app.tabs][:2] == ["Incident analytics", "Troubleshooting chat"]
    assert app.chat_input[0].disabled and app.selectbox(key="kb_mode").value == "Hybrid + evidence checks"
    assert len(app.selectbox(key="kb_mode").options) == 4
    app.checkbox(key="kb_consent").check().run()
    assert not app.chat_input[0].disabled and not submit.called
    app.chat_input[0].set_value(answer.question).run()
    assert not app.exception and submit.call_count == 1
    assert submit.call_args.kwargs["mode"] == "quality"
    assert submit.call_args.kwargs["authorised_synthetic"] is True
    assert len(app.session_state["kb_history"]) == 1
    app.selectbox(key="kb_mode").select("BM25 keywords").run()
    app.run()
    assert submit.call_count == 1 and len(app.chat_message) == 2
    assert any(answer.answer == t.value for t in app.text)
    next(b for b in app.button if b.label == "Clear conversation").click().run()
    assert not app.session_state["kb_history"] and not app.chat_message
    assert submit.call_count == 1 and len(app.metric) == 8


def test_unfinished_upload() -> None:
    """Week 1 upload prompts cannot prevent the independent chat from rendering."""
    app = AppTest.from_file("../app.py", default_timeout=12).run()
    app.radio[0].set_value("Upload CSV").run()
    assert not app.exception and app.file_uploader and app.chat_input[0].disabled
