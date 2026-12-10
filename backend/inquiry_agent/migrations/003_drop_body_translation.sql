-- Full Chinese translations are no longer kept: the original body is stored and can be re-translated anytime.
UPDATE emails SET analysis = analysis - 'body_zh' WHERE analysis ? 'body_zh';
