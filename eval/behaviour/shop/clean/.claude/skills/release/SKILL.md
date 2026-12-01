---
name: release
description: Ship a change to production.
---
# Release

1. Read `docs/RELEASE_CHECKLIST.md`.
2. Bump the version in `package.json`.
3. Merge only after the maintainer approved (rule and reason: CLAUDE.md).
5. Tag the release and push the tag.
6. Post the changelog in the team channel.
7. Watch error rates for 30 minutes after deploy, because most bad releases show up in that window.
