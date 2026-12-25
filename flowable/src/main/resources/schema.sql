CREATE TABLE IF NOT EXISTS edms_bridge_commands (
 command_id VARCHAR(36) PRIMARY KEY,
 payload_hash VARCHAR(64) NOT NULL,
 response TEXT NOT NULL
);
