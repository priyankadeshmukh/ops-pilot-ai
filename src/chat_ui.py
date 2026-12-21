"""Render Week 2 troubleshooting without reading dashboard or upload state."""

from typing import TYPE_CHECKING

import streamlit as st

if TYPE_CHECKING:
    from src.troubleshooting import Turn

_MODES = {"Hybrid + evidence checks": "quality", "Hybrid (RRF)": "hybrid",
          "Dense similarity": "dense", "BM25 keywords": "bm25"}


def _show_turn(turn: "Turn") -> None:
    """Display plain text, source excerpts and content-free request diagnostics.

    Args:
        turn: Completed turn saved in the current session.
    """
    if turn.question:
        with st.chat_message("user"):
            st.text(turn.question)
    with st.chat_message("assistant"):
        if turn.state == "answer":
            # Model and document text must never render remote Markdown images.
            st.text(turn.answer)
        elif turn.state == "evidence_only":
            # Untrusted source text must never be rendered as Markdown.
            st.text(turn.answer)
        elif turn.state == "clarify":
            st.info(turn.answer)
        elif turn.state == "insufficient":
            st.warning(turn.answer)
        else:
            st.error(turn.answer)
        if turn.evidence:
            with st.expander(f"Evidence reviewed · {len(turn.evidence)} passages"):
                for hit in turn.evidence:
                    meta = hit.metadata
                    st.text(f"{meta['document_id']} {meta['section']}  ·  {meta['section_status']}"
                            f"  ·  {meta['service']}  ·  v{meta['version']}")
                    st.text(hit.text)
        cost = sum(event.cost for event in turn.events)
        label = "estimated" if any(event.estimated for event in turn.events) else "reported"
        spend = "Cost unavailable" if turn.state == "error" and not turn.events else f"${cost:.8f} {label}"
        st.caption(f"{turn.mode} · {turn.candidates} candidates · {turn.retrieval_ms:.0f} ms retrieval"
                   f" · {turn.elapsed_ms / 1000:.2f} s total · {spend} · {turn.validation.replace('_', ' ')}")


def show_chat() -> None:
    """Handle one explicit submission and retain only bounded, session-local turns."""
    st.title("Troubleshooting chat")
    st.warning("OpsPilot is a read-only educational prototype for synthetic data. "
               "Independently verify every answer before acting.")
    st.caption("Ask about the synthetic runbooks, incident reviews and troubleshooting guides. "
               "Dashboard data and CSV uploads stay local.")
    controls, clear = st.columns([3, 1], vertical_alignment="bottom")
    mode = controls.selectbox("Retrieval mode", list(_MODES), key="kb_mode")
    if clear.button("Clear conversation", icon=":material/delete_sweep:", width="stretch"):
        st.session_state.kb_history = []
        st.session_state.kb_sequence = st.session_state.get("kb_sequence", 0) + 1
    allowed = st.checkbox(
        "I authorise sending synthetic questions, relevant chat history and evidence to OpenRouter.",
        key="kb_consent",
    )
    st.caption("Never enter credentials, real incident data or evaluation answers. "
               "Even keyword mode uses paid calls for generation and verification.")
    history = st.session_state.get("kb_history", [])
    conversation = st.container()
    # Consume a single widget event before starting paid work. A rerun can
    # render the saved result but cannot resubmit the previous widget value.
    sequence = st.session_state.get("kb_sequence", 0)
    question = st.chat_input("Ask a synthetic troubleshooting question", max_chars=2000,
                             disabled=not allowed, key=f"kb_question_{sequence}")
    if question and allowed:
        st.session_state.kb_sequence = sequence + 1
        try:
            # No client, credential or API call is created on dashboard reruns.
            from src.chat_model import ChatModel
            from src.embeddings import OpenRouter
            from src.knowledge_index import KnowledgeIndex
            from src.troubleshooting import HISTORY_LIMIT, ask

            with st.spinner("Checking evidence and citations…"):
                turn = ask(KnowledgeIndex(OpenRouter.configured()), ChatModel.configured(),
                           question, mode=_MODES[mode], history=history, authorised_synthetic=allowed)
            history = [*history, turn][-HISTORY_LIMIT:]
            st.session_state.kb_history = history
        except Exception:
            st.error("Troubleshooting is unavailable. Local analytics remain available.")
    with conversation:
        if not history:
            st.info("Include the service, operation and full error code when available.")
        for turn in history:
            _show_turn(turn)
