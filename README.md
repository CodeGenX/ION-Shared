# ION Shared Capabilities

ION-Shared holds the capabilities that more than one product uses. Each capability is built once, here, and every product takes it at a version it picks.

A capability is a piece of a product that has stopped belonging to one product: the kit that keeps help pages in one format, the service that sends email, the service that carries events. It moves here so that a fix is made once and each product takes it when it is ready.

## The capabilities

| Folder | What it is | Status |
| --- | --- | --- |
| [help-kit/](help-kit/README.md) | The page format, the page templates and the page checks that every product's help uses | Version 0.1.0 |
| `email/` | The service that sends email | Planned, not created |
| `cloudevents/` | The service that carries events between products | Planned, not created |

One repo, one top-level folder per capability. Nothing is shared between the folders: each one can be read, built and versioned without the others.

## The rules every capability follows

| Rule | What it means |
| --- | --- |
| **Its own life** | Each capability has its own version (1.4.2, where a change that breaks its users raises the first number), its own change log, its own checks and a named owner. |
| **Used at a pinned version** | A product names the exact version it uses. A new version never reaches a product by surprise. |
| **Never edited in place** | A product does not change its copy. A fix lands here first; each product then moves its pin when it is ready. |
| **No product content** | No product's or customer's content, data or names. Every example is made up. |
| **Moved in with its history, by its owner** | A capability that leaves a product comes here with its history, and that product's owner does the move. |

## Versions and tags

Each capability is tagged with its own name, so two capabilities never share a version number:

```text
help-kit-v0.1.0
```

A product pins a capability to one of its tags. How a capability is published depends on what it is: a library as a package pinned to a tag, a running service as a container image pinned by its digest, with its interface versioned in its folder.

## Checks

Each capability has a workflow of its own under `.github/workflows/`, named after its folder, which runs only when that folder changes. The workflows run on GitHub's hosted runners. This repo is public, so it never uses a self-hosted runner. The actions a workflow uses are pinned by commit, and [dependabot](.github/dependabot.yml) proposes their updates.

## Owners

| Capability | Owner |
| --- | --- |
| help-kit | CodeGenX |

The same owners are in [.github/CODEOWNERS](.github/CODEOWNERS), so a change to a capability's folder asks for its owner's review.

## License

No license yet: all rights reserved.
