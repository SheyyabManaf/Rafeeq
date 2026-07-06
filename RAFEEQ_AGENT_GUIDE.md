# Rafeeq Agent Guide

## Finding, Updating, and Troubleshooting Your Agents

This guide is intended to help Rafeeq users find their agents, open them, update them, and troubleshoot common issues on their own.

> Optional screenshot: Explore Agents landing view

## Finding Your Agent

To find an agent in Rafeeq:

1. Open Rafeeq.
2. Click **Explore Agents** in the left sidebar.
3. Start in the **Mine** tab.
4. Search for the agent by name.

The **Mine** tab usually includes:

- Agents you created
- Agents shared directly with you

The **Corporate** tab usually includes:

- Public agents available to a wider set of users

Important search tip:
If you do not find the agent the first time, try searching again using underscores instead of spaces.


> Optional screenshot: Search example showing spaces and underscores

## Opening an Agent

Once you find the agent in **Explore Agents**:

1. Single-click the agent card to select it.
2. Double-click the card to start a focused chat with that agent.

A focused chat sends your messages directly to that specific agent.

## Editing an Agent

If you are the owner of the agent, you can edit it.

1. Find the agent card in **Explore Agents**.
2. Click the three-dot menu on the card.
3. Click **Edit**.

If you do not see the **Edit** option, you most likely do not own that agent.

> Optional screenshot: Three-dot menu with Edit selected

## What You Can Update

For a **Simple Assistant**, users can usually update:

- Name
- Description
- Nicknames
- AI model
- System prompt
- Greeting
- Sharing settings
- Uploaded files
- SharePoint settings

For a **Database Assistant**, users can usually update:

- Name and description
- Database type
- Connection settings
- Authentication settings
- DDL statements
- Documentation
- Question and SQL example pairs
- SQL prompt modifier
- Sharing settings

## First Checks When an Agent Is Not Working Correctly

Users should review the agent settings carefully.

In general, users should check:

1. That they opened the correct agent from **Explore Agents**.
2. That they are testing in a focused chat with that agent.
3. That they are editing the correct agent.
4. That the agent name, description, and other core settings still look correct.
5. That any files, SharePoint sources, or database settings the agent depends on are still valid.
6. That they re-test with a simple known question after making updates.

For some Simple Assistants, changing to a newer or more capable model may help significantly, but users should still review all agent settings rather than only changing the model.

## If a Simple Assistant Is Not Responding Well

The first place to check is **Edit Agent**.

Review the full agent configuration.
Users should review all important settings, including:

- AI model
- System prompt
- Greeting
- Uploaded files
- SharePoint settings
- Sharing settings if access is part of the problem

### Review the AI model

If a Simple Assistant is not responding, responding poorly, or giving weaker answers than expected, review the selected AI model as part of the full configuration check.

### Review the system prompt

Confirm the system prompt clearly explains:

- What the agent is supposed to do
- What it should not do
- What knowledge it should rely on
- Any important business rules or response rules

If the prompt is vague, outdated, or too broad, the agent may behave inconsistently.

### Review files and knowledge sources

If the assistant depends on uploaded files, make sure the expected files are still there.

If the agent depends on grounding data and something appears to be missing, check whether:

- The file type is supported in Rafeeq
- The file was larger than 10 MB
- The file needs to be added again in Rafeeq

If the agent depends on SharePoint, review:

- The SharePoint URL
- Authorization
- Whether the intended files are actually available

### Re-test with a simple known question

After making changes, save the agent and test it with a simple question where the expected answer is already known. This makes it easier to tell whether the change helped.

> Optional screenshot: Simple Assistant edit screen with key settings highlighted

## If a Database Assistant Is Not Working

For Database Assistants, the most common issues are in the connection settings or training inputs.

The owner should open **Edit Agent** and review the configuration carefully.

### Check the connection settings

Make sure the correct datasource is selected and the connection details are accurate.

Users should verify items such as:

- Account or server
- Database name
- Schema
- Authentication method
- Username and password if required
- Warehouse or role if required

If credentials changed, expired, or were entered incorrectly, the agent may stop working.

### Check authentication type

For Snowflake, users should confirm the correct authentication mode is selected. If the wrong authentication method is set, the agent may fail even when the rest of the fields look correct.

### Check DDL, documentation, and examples

Database Assistants depend heavily on the training information provided in the UI.

Users should review:

- DDL statements
- Documentation
- Question and SQL examples
- SQL prompt modifier


### Check training status

If training status is shown in the edit view, review it. If training failed, correct the training inputs and save again before re-testing.


> Optional screenshot: Database Assistant edit screen with connection and training fields highlighted

## General File and Grounding Guidance

If a user expects the agent to use older grounding data and that data is missing, the most common reasons are:

- The file type is not supported in Rafeeq
- The file was too large, especially if it was over 10 MB
- The file needs to be uploaded again in Rafeeq

Users should also keep in mind that chat uploads and grounding behavior have file type and size limits.


## Quick Summary

In Rafeeq, use **Explore Agents** to find your agent, starting in the **Mine** tab. Search by name, and if needed, try the same name again using underscores instead of spaces. Open the agent by double-clicking the card to start a focused chat. If you own the agent, use the three-dot menu and select **Edit** to update it. When an agent is not working as expected, review all of the agent settings carefully. For Simple Assistants, the AI model may be one important setting to revisit, and switching to a newer model may help. For Database Assistants, review the database connection settings, credentials, authentication method, and training inputs such as DDL and example SQL. If grounding data is missing, check whether the file type is supported and whether the file may have been over 10 MB.