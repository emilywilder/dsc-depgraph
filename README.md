# dsc-dependson-graph

A command-line tool that draws the `dependsOn` graph of [Microsoft DSC v3](https://learn.microsoft.com/powershell/dsc/overview) configuration documents as a [Graphviz](https://graphviz.org/) diagram.

![dependsOn graph of a real DSC home configuration](docs/example.svg)

*The home configuration from [winfiles](https://github.com/emilywilder/winfiles), my Windows setup managed with DSC v3, drawn with `--detail linked`. Blue boxes are included modules, tan boxes are custom resources, white boxes are built-in resources, and each arrow points from a resource to what it depends on.*

## Why

DSC v3 configurations get large quickly. Once a document pulls in a dozen modules through `Microsoft.DSC/Include`, and resources in each of them declare `dependsOn` links, it's hard to see from the YAML alone what will run first, which modules are tangled together, or whether a dependency points at something that isn't there. This tool reads the documents the same way DSC does and draws the result, so the ordering can be checked at a glance and reviewed alongside the code.

## What it does

- **Follows includes.** Each `Microsoft.DSC/Include` is resolved to the file it names (relative to the `dsc` folder) and its resources are drawn inside it, recursively. Include cycles and missing files are reported, not followed.
- **Draws dependencies.** Each `dependsOn: "[resourceId('Type', 'Name')]"` becomes an arrow from the resource to the one it depends on. Dependencies that can't be parsed, or that point outside their document, are reported as warnings.
- **Marks custom resources.** Resource types with a manifest in `<dsc>/resources/*.dsc.resource.json` are drawn in a different colour from built-in ones.
- **Three levels of detail.**
  - `includes` (default): one box per included module, with a resource count.
  - `linked`: modules are expanded to show the resources that take part in a `dependsOn`.
  - `all`: every resource is drawn.
- **Any output format.** Without `-o` it prints the DOT source to stdout. With `-o`, a `.dot` file gets the source and any other extension (`.svg`, `.png`, `.pdf`, ...) is rendered with Graphviz.

## Install

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/), and Graphviz (the `dot` program) for rendering images.

```sh
# Install Graphviz, e.g.
winget install Graphviz.Graphviz     # Windows
brew install graphviz                # macOS
sudo apt install graphviz            # Debian/Ubuntu

# Install the tool
uv tool install git+https://github.com/emilywilder/dsc_dependsOn_graph

# ...or run it once without installing
uvx --from git+https://github.com/emilywilder/dsc_dependsOn_graph dsc-dependson-graph --help
```

## Usage

```text
dsc-dependson-graph [-d DSC] [--detail {includes,linked,all}] [-t TITLE] [-o OUTPUT] [documents ...]
```

| Option | Meaning |
| --- | --- |
| `documents` | Documents to draw. Default: every `*.dsc.yaml` directly in the dsc folder. |
| `-d`, `--dsc` | The dsc folder that include paths and `resources/` are relative to. Default: `./dsc`. |
| `--detail` | `includes`, `linked` or `all` (see above). Default: `includes`. |
| `-t`, `--title` | A title for the graph. |
| `-o`, `--output` | Output file. `.dot` writes the source; any other extension is rendered by Graphviz. |

Examples:

```sh
# Overview of every top-level document in ./dsc
dsc-dependson-graph -o deps.svg

# One document, showing the resources that take part in dependsOn
dsc-dependson-graph --detail linked -o home.svg dsc/home.dsc.yaml

# Pipe the DOT source to another Graphviz layout
dsc-dependson-graph --detail all | dot -Tpng -o deps.png
```

It expects a layout like this:

```text
dsc/
├── home.dsc.yaml          # top-level documents
├── system.dsc.yaml
├── modules/               # anything Microsoft.DSC/Include points at
│   └── ...
└── resources/             # optional: custom resource manifests
    └── *.dsc.resource.json
```

## Built with

- Python 3.11, packaged with [uv](https://docs.astral.sh/uv/) and [hatchling](https://hatch.pypa.io/) (`src/` layout, `dsc-dependson-graph` console script)
- [PyYAML](https://pyyaml.org/) to read DSC documents
- [graphviz](https://graphviz.readthedocs.io/) for building and rendering the graph

## License

[MIT](LICENSE)
