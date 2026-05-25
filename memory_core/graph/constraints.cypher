CREATE CONSTRAINT project_name IF NOT EXISTS
FOR (p:Project) REQUIRE p.name IS UNIQUE;

CREATE CONSTRAINT memory_id IF NOT EXISTS
FOR (m:Memory) REQUIRE m.id IS UNIQUE;

CREATE CONSTRAINT entity_key IF NOT EXISTS
FOR (e:Entity) REQUIRE (e.project, e.name) IS UNIQUE;

CREATE CONSTRAINT symbol_key IF NOT EXISTS
FOR (s:Symbol) REQUIRE (s.project, s.name) IS UNIQUE;

CREATE CONSTRAINT file_key IF NOT EXISTS
FOR (f:File) REQUIRE (f.project, f.path) IS UNIQUE;

CREATE CONSTRAINT topic_key IF NOT EXISTS
FOR (t:Topic) REQUIRE (t.project, t.name) IS UNIQUE;
