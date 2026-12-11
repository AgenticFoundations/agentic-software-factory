from uuid import uuid4

from asf_contracts.agents import PublishedAgent, dump_agents, load_agents


def test_published_agents_round_trip_through_yaml() -> None:
    agent = PublishedAgent(
        id=uuid4(),
        agent_key="chat",
        name="chat-1",
        system_prompt="Multi-line\nprompt: with a colon.",
        tools=("run_command",),
        capabilities=("chat",),
    )
    assert load_agents(dump_agents([agent])) == [agent]


def test_an_empty_file_has_no_agents() -> None:
    assert load_agents("") == []
    assert load_agents(dump_agents([])) == []
