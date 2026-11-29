-- Run once after `firebase deploy --only dataconnect` (SQL Connect doesn't create vector indexes).
CREATE INDEX IF NOT EXISTS story_embedding_idx ON story USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS entity_embedding_idx ON entity USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS community_embedding_idx ON community USING hnsw (embedding vector_cosine_ops);
