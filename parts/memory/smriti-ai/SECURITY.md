# Security

| Threat | Answer | Tested |
|---|---|---|
| One tenant or agent reads another's memory | One rule in `Scope.visible` is part of every query on memories. "Not there" and "not yours" give the same answer | `test_isolation_and_erasure.py`, over all read and write calls |
| Erased text survives | All versions, facts, names, vectors, index words, links and derived summaries go. SQLite overwrites the space (`secure_delete`), and the write-ahead file is emptied | the test searches the bytes on disk |
| The log keeps what was erased | It holds ids, times and counts, never text, questions or hashes of text | yes |
| Secrets or personal numbers get stored | Private keys, access keys, passwords, PAN, Aadhaar and card numbers are cut out before storing. Patterns miss some: this is a net, not a guarantee | yes |
| Stored text gives orders to a model | `context()` returns JSON lines, and `<` is escaped. The reading program must still tell its model that this is data | yes |
| A question acts as a query | Values are bound, search words are quoted | yes |
| The service is open to others | It listens on this computer only. For other addresses it demands a certificate. Tokens are 256-bit and stored as hashes. Host names are checked | yes |
| The client leaks its token | https except to this computer; redirects are not followed | partly |
| Too much input | 8 MB for a call, 500 memories in a batch | yes |

## Not covered

- The file is not encrypted. Use the disk encryption of the computer. Whoever can read the file can read everything.
- Backups and copies of the file are outside SMRITI: erase there too.
- Word statistics for BM25 are shared by the namespaces of one file. Scores could in theory hint at how common a word is
  elsewhere. Use one file for each customer if that matters.
- There is no limit on the number of calls.

Report a problem to the owner of the repository privately, not in a public issue.
