set executor_batching=true;
\timing
SELECT COUNT(*) FROM hits WHERE AdvEngineID > 0 AND IsRefresh = 0 AND DontCountHits = 0;
