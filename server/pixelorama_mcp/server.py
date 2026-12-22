"""MCP tools for drawing in Pixelorama."""

from mcp.server.fastmcp import FastMCP

from .bridge import Bridge

mcp = FastMCP("pixelorama")


@mcp.tool()
def status() -> dict:
    """Check the connection and describe the current project: name, size, layers, frames and
    active cel. Indices start at 0 and layer 0 is the bottom one."""
    with Bridge() as bridge:
        return bridge.call("status")


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
