Test only: the `a2a_daemon` cancel tests now wait for the "canceled" audit record instead of reading the audit once, which made them flaky on CI.
