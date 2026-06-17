set executor_batching=true;
\timing
SELECT AVG(ResolutionWidth), AVG(AdvEngineID), AVG(UserID), AVG(WatchID), AVG(ClientIP) FROM hits;
