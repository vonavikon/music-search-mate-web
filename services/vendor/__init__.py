"""Copies of third-party packages that the service keeps as a copy, not as a dependency.

injection_reaction: vonavikon/injection-reaction (a public repository).
The service is built without access to external repositories, so the code
lives as a copy and the version is pinned by hashes: the source commit and
the hash of every file are recorded in INJECTION_REACTION_SOURCE next to the
package and are checked by tests/test_injection_reaction.py."""
