from rafeeq.utils.agent_access import build_agent_access_filter, build_agent_registry_filter


def test_access_filter_includes_direct_public_and_group_clauses():
    filter_query = build_agent_access_filter(
        user_id="user-1",
        user_groups=["group-1", "group-2"],
        include_public=True,
    )

    assert "owner_id eq 'user-1'" in filter_query
    assert "users/any(u: u eq 'user-1')" in filter_query
    assert "public eq 'true'" in filter_query
    assert "groups/any(g: g eq 'group-1')" in filter_query
    assert "groups/any(g: g eq 'group-2')" in filter_query


def test_access_filter_can_exclude_public_agents():
    filter_query = build_agent_access_filter(
        user_id="user-1",
        user_groups=["group-1"],
        include_public=False,
    )

    assert "public eq 'true'" not in filter_query
    assert "owner_id eq 'user-1'" in filter_query
    assert "users/any(u: u eq 'user-1')" in filter_query
    assert "groups/any(g: g eq 'group-1')" in filter_query


def test_registry_filter_scopes_specific_assistant_for_user_access():
    filter_query = build_agent_registry_filter(
        user_id="user-1",
        user_groups=["group-1"],
        include_public=True,
        assistant_id="assistant-1",
    )

    assert filter_query.startswith("assistant_id eq 'assistant-1' and (")
    assert "owner_id eq 'user-1'" in filter_query
    assert "groups/any(g: g eq 'group-1')" in filter_query


def test_admin_specific_assistant_filter_bypasses_access_clauses():
    filter_query = build_agent_registry_filter(
        user_id="user-1",
        user_groups=["group-1"],
        assistant_id="assistant-1",
        is_admin=True,
    )

    assert filter_query == "assistant_id eq 'assistant-1'"


def test_registry_filter_escapes_odata_values():
    filter_query = build_agent_registry_filter(
        user_id="user'1",
        user_groups=["group'1"],
        assistant_id="assistant'1",
    )

    assert "assistant_id eq 'assistant''1'" in filter_query
    assert "owner_id eq 'user''1'" in filter_query
    assert "groups/any(g: g eq 'group''1')" in filter_query