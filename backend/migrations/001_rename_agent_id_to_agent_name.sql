-- Migration: Rename agent_id column to agent_name in message_ratings
-- Date: 2026-05-14
-- Reason: Column stores agent name strings (e.g. "data_analyst"), not UUIDs.

ALTER TABLE message_ratings RENAME COLUMN agent_id TO agent_name;
