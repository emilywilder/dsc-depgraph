default:
    @just --list

# Install dsc-depgraph on your PATH
install:
    uv tool install --reinstall .

# Remove the installed tool
uninstall:
    uv tool uninstall dsc-depgraph
