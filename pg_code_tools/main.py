from fastmcp import FastMCP
import os
symbol_file_path="/home/user/create_pg_super_document-master/generated_docs"

mcp = FastMCP("BDC_Bench")

@mcp.tool()
def find_symbol_file(symbol_name:str) -> str:
    """
        retrun the detailed description of a symbol in postgresql
        symbol_name:the name of a symbol(function or struct) you want to search.
        Note: just input the name,don't give params,decotator or return type.
    """
    filepath=os.path.join(symbol_file_path,f"{symbol_name}.md")
    try:
        with open(filepath, 'r') as f:
            content = f.read()
            index=content.find("## Overview")
            result = content[index:]
        return result
    except Exception as e: 
        return f"find symbol description fail.{e}"
if __name__ == '__main__':
    mcp.run(transport="stdio")