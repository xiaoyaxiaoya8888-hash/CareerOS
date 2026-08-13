# All committed demo and evaluation data is synthetic and honestly labeled

Every dataset committed to the repo — the demo workspace, the golden sets, the example JDs, the fictional candidate — is synthetic by construction: fictional people, fictional companies, fictional postings. No real resume, contact detail, job URL, or personal fact is ever committed; no benchmark numbers are published, only runnable evaluation scripts whose output anyone can reproduce.

**Considered options**: anonymized real data — rejected: anonymization of resumes and JDs is unreliable and the provenance of "real" data invites privacy failures; publishing measured eval numbers as claims — rejected: numbers in a README rot and invite trust without reproduction.

**Consequences**: the demo candidate is named and documented as fictional in demo/README.md; datasets/eval/README.md describes how each golden set was constructed; CI runs the eval suite on every push so the reported numbers are always reproducible, never quoted from memory.
