"""Draw the dependsOn graph of DSC configuration documents, as a Graphviz graph.

Documents are the files named, or with none, every *.dsc.yaml directly in the dsc folder. Each
Microsoft.DSC/Include is followed to the file it names (relative to the dsc folder), so the
modules a document pulls in are drawn inside it. An arrow runs from a resource to what it dependsOn.
Resources whose type has a manifest in <dsc>/resources are custom, and are drawn in a different colour.

    dsc-depgraph [-d dsc] [--detail includes|linked|all] [-o file] [document ...] > deps.dot

-o picks the output from its extension: .dot writes the source, anything else (.svg, .png, ...) is
rendered with the `dot` program. Detail is how much of each module is drawn: includes (the default)
only the includes, as boxes; linked also the resources that take part in a dependsOn; all every one.
"""

import argparse
import itertools
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

import graphviz
import yaml

from dsc_depgraph import __version__

PROG = "dsc-depgraph"
INCLUDE = "Microsoft.DSC/Include"
DOCUMENT_COLOUR = "#f4f4f4"
INCLUDE_COLOUR = "#dbe7f5"
CUSTOM_COLOUR = "#f5e3b8"
BUILTIN_COLOUR = "#ffffff"


def die(message: str) -> None:
    sys.exit(f"{PROG}: {message}")


def warn(message: str) -> None:
    print(f"{PROG}: {message}", file=sys.stderr)


@dataclass
class Resource:
    uid: str
    type: str
    name: str
    deps: list[tuple[str, str]]
    include: Path | None = None
    children: list["Resource"] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str]:
        return (self.type, self.name)

    def count(self) -> int:
        """Resources below this one, not counting includes."""
        return sum(c.count() if c.include else 1 for c in self.children)


def parse_dependency(text: str) -> tuple[str, str] | None:
    """'[resourceId('Type', 'Name')]' -> ('Type', 'Name')."""
    text = text.strip()
    prefix, suffix = "[resourceId(", ")]"
    if not (text.startswith(prefix) and text.endswith(suffix)):
        return None
    parts = [p.strip().strip("'\"") for p in text[len(prefix):-len(suffix)].split(",", 1)]
    return (parts[0], parts[1]) if len(parts) == 2 else None


class Loader:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.ids = itertools.count()

    def load(self, path: Path, trail: tuple[Path, ...] = ()) -> list[Resource]:
        try:
            document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as error:
            warn(f"{path}: {error}")
            return []
        resources = []
        for entry in document.get("resources") or []:
            deps = []
            for text in entry.get("dependsOn") or []:
                dep = parse_dependency(str(text))
                if dep:
                    deps.append(dep)
                else:
                    warn(f"{path}: can't read dependsOn {text!r} of {entry.get('name')}")
            resource = Resource(f"n{next(self.ids)}", entry.get("type", "?"), str(entry.get("name", "?")), deps)
            if resource.type == INCLUDE:
                target = (self.root / entry["properties"]["configurationFile"]).resolve()
                if target in trail or target == path.resolve():
                    warn(f"{path}: {target.name} includes itself, not following it")
                elif not target.is_file():
                    warn(f"{path}: {resource.name} includes {target}, which doesn't exist")
                else:
                    resource.include = target
                    resource.children = self.load(target, (*trail, path.resolve()))
            resources.append(resource)
        return resources


def custom_types(resources_dir: Path) -> set[str]:
    types = set()
    for manifest in resources_dir.glob("*.dsc.resource.json"):
        try:
            types.add(json.loads(manifest.read_text(encoding="utf-8"))["type"])
        except (OSError, KeyError, json.JSONDecodeError) as error:
            warn(f"{manifest}: {error}")
    return types


class Drawer:
    def __init__(self, detail: str, custom: set[str], root: Path) -> None:
        self.detail = detail
        self.custom = custom
        self.root = root
        self.edge_count = 0

    def shown(self, resource: Resource, linked: set[tuple[str, str]]) -> bool:
        return resource.include is not None or self.detail == "all" or (
            self.detail == "linked" and resource.key in linked
        )

    def relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.root).as_posix()
        except ValueError:
            return path.as_posix()

    def anchor(self, resource: Resource) -> str:
        """The node an edge to this resource ends at; an include's cluster has an invisible one."""
        return f"{resource.uid}_anchor" if resource.include and self.detail != "includes" else resource.uid

    def draw_scope(self, graph, resources: list[Resource]) -> None:
        linked = {r.key for r in resources if r.deps} | {d for r in resources for d in r.deps}
        for resource in resources:
            if not self.shown(resource, linked):
                continue
            if resource.include is None:
                fill = CUSTOM_COLOUR if resource.type in self.custom else BUILTIN_COLOUR
                graph.node(resource.uid, f"{resource.name}\n{resource.type}", shape="box", style="filled",
                           fillcolor=fill)
                continue
            label = f"{resource.name}\n{self.relative(resource.include)}"
            if self.detail == "includes":
                graph.node(resource.uid, f"{label}\n{resource.count()} resources", shape="box",
                           style="filled,rounded", fillcolor=INCLUDE_COLOUR)
                continue
            with graph.subgraph(name=f"cluster_{resource.uid}") as cluster:
                cluster.attr(label=label, style="filled,rounded", fillcolor=INCLUDE_COLOUR)
                cluster.node(self.anchor(resource), "", shape="point", width="0.05", style="invis")
                self.draw_scope(cluster, resource.children)

        by_key = {r.key: r for r in resources}
        for resource in resources:
            if not self.shown(resource, linked):
                continue
            for dep in resource.deps:
                target = by_key.get(dep)
                if target is None:
                    warn(f"{resource.name} dependsOn {dep[0]} '{dep[1]}', which isn't in the same document")
                    continue
                attrs = {}
                if resource.include and self.detail != "includes":
                    attrs["ltail"] = f"cluster_{resource.uid}"
                if target.include and self.detail != "includes":
                    attrs["lhead"] = f"cluster_{target.uid}"
                graph.edge(self.anchor(resource), self.anchor(target), **attrs)
                self.edge_count += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Graph the dependsOn links of DSC configuration documents.")
    parser.add_argument("documents", nargs="*", type=Path, help="documents to draw (default: *.dsc.yaml in --dsc)")
    parser.add_argument("-d", "--dsc", type=Path, default=Path("dsc"), help="the dsc folder (default: ./dsc)")
    parser.add_argument("--detail", choices=["includes", "linked", "all"], default="includes",
                        help="how much of each module to draw (default: includes)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-t", "--title", help="graph title")
    parser.add_argument("-o", "--output", type=Path, help="write here; .dot is source, anything else is rendered")
    args = parser.parse_args()

    dsc = args.dsc.resolve()
    if not dsc.is_dir():
        die(f"{dsc} isn't a folder")
    documents = [d.resolve() for d in args.documents] or sorted(dsc.glob("*.dsc.yaml"))
    if not documents:
        die(f"no *.dsc.yaml documents in {dsc}")

    loader = Loader(dsc)
    graph = graphviz.Digraph("dsc", comment="dependsOn graph of DSC configuration documents")
    graph.attr(rankdir="LR", compound="true", fontname="Helvetica", labelloc="t")
    graph.attr("node", fontname="Helvetica", fontsize="10")
    graph.attr("edge", fontname="Helvetica", fontsize="9")
    if args.title:
        graph.attr(label=args.title)

    drawer = Drawer(args.detail, custom_types(dsc / "resources"), dsc)
    for document in documents:
        if not document.is_file():
            die(f"{document} isn't a file")
        with graph.subgraph(name=f"cluster_{next(loader.ids)}") as cluster:
            cluster.attr(label=drawer.relative(document), style="filled", fillcolor=DOCUMENT_COLOUR)
            drawer.draw_scope(cluster, loader.load(document))

    if args.output is None:
        sys.stdout.write(graph.source)
    elif args.output.suffix == ".dot":
        args.output.write_text(graph.source, encoding="utf-8")
    else:
        try:
            args.output.write_bytes(graph.pipe(format=args.output.suffix.lstrip(".")))
        except graphviz.ExecutableNotFound:
            die("the Graphviz `dot` program isn't installed or isn't on PATH")
    print(f"{len(documents)} documents, {drawer.edge_count} dependsOn edges", file=sys.stderr)


if __name__ == "__main__":
    main()
