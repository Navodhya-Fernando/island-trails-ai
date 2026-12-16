
"""Mock backend for independent frontend development."""

from app.schemas import REFUSAL, AskRequest, AskResponse, Source


def mock_ask(request: AskRequest) -> dict:
    """Return a simulated response matching the /ask contract."""

    question = request.question.lower()

    if "sigiriya" not in question:
        response = AskResponse(
            answer=REFUSAL,
            refused=True,
            sources=[],
            tool_calls=[],
            latency_ms=320,
        )
        return response.model_dump(mode="json")

    response = AskResponse(
        answer=(
            "Sigiriya is an ancient rock fortress in Sri Lanka. [1] "
            "It is a UNESCO World Heritage Site. [2]"
        ),
        refused=False,
        sources=[
            Source(
                n=1,
                chunk_id="mock-sigiriya-001",
                place_name="Sigiriya",
                title="Sigiriya",
                section="Introduction",
                source_url="https://en.wikipedia.org/wiki/Sigiriya",
                date_downloaded="2026-12-12",
            ),
            Source(
                n=2,
                chunk_id="mock-sigiriya-002",
                place_name="Sigiriya",
                title="Ancient City of Sigiriya",
                section="Overview",
                source_url="https://whc.unesco.org/en/list/202/",
                date_downloaded="2026-12-12",
            ),
        ],
        tool_calls=[],
        latency_ms=850,
    )

    return response.model_dump(mode="json")
