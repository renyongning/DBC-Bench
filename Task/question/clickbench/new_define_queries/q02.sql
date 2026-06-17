set executor_batching=true;
\timing
SELECT COUNT(*) FROM hits WHERE AdvEngineID > 0;