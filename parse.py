# parse.py
# author:   Adam Kinzel
# login:    xkinzea00
# brief:    this script checks the lexical, syntactic and static
#           semantic validity of input code and outputs an XML representation
#           of this code

import argparse
import sys
from lark import Lark, Tree, Token, Visitor, UnexpectedCharacters, UnexpectedToken
import xml.etree.ElementTree as ET

### ARGUMENT PARSING ###

parser = argparse.ArgumentParser(add_help=False)
args_num = len(sys.argv)

parser.add_argument(
        "-h", "--help",
        action="store_true",
)

args, invalid_args = parser.parse_known_args()    

if args.help and args_num > 2:
        print("Error: --help / -h cannot be used with other arguments.", file=sys.stderr)
        sys.exit(10)

if args.help:
        print("This is a very useful help message")
        sys.exit(0)

if invalid_args:
        print(f"Error: Unrecognized arguments {invalid_args}", file=sys.stderr)
        sys.exit(10)

### END OF ARGUMENT PARSING ###


### GRAMMAR DEFINITION ###

"""
Extracting first comment of file for XML representation
"""
first_comment = None
def lexer_callback(token):
        global first_comment
        if first_comment is None:
                first_comment = token.value.strip('"')

"""
Lark grammar definition
"""
grammar = r'''
        start: program

        program: class_+

        class_: "class" CID ":" CID "{" method* "}"

        method: selector block
                |  // empty

        selector: ID | ID_COLON selector_tail

        selector_tail: ID_COLON+
                |  // empty

        block: "[" block_content "]"
                | "[" "|" "]"

        block_content: block_par "|" block_stat
                | block_par "|"
                | "|" block_stat
                | // empty

        block_par: COLON_ID+
                | // empty
        
        //block_stat: ID ":=" expr "." block_stat | ID ":=" expr "."  // Require at least one statement
        block_stat: (ID ":=" expr ".")+

        expr: expr_base expr_tail

        expr_tail: ID  // parameterless selector
                | expr_sel

        expr_sel: (ID_COLON expr_base)+
                |  // empty
        
        expr_base: INT  
                | STR  
                | CID  
                | ID  
                | block
                | "(" expr ")"

        RESERVED: "self" | "class" | "super" | "nil" | "true" | "false"
        
        // Terminals
        ID: /[a-z_][a-zA-Z0-9_]*/
        CID: /[A-Z][A-Za-z0-9]*/
        COLON_ID: /:[a-z_][a-zA-Z0-9_]*/    // ":id"
        ID_COLON: /[a-z_][a-zA-Z0-9_]*:/    // "id:"

        INT: /[0-9]+/
        //STR: /'([^'\\]|\\.)*'/
        STR: /'([^'\\]|\\[nt'\\])*'/
        COMMENT: /"[^"]*"/

        // Ignored characters
        %import common.WS
        %ignore WS
        %ignore COMMENT           
'''

### END OF GRAMMAR DEFINITON ###


### INPUT FILE HANDLING ###

input = sys.stdin.read()

"""
Initiating lark parser
"""
parser_global = Lark(grammar, start="program", parser="lalr", lexer="basic",  lexer_callbacks={"COMMENT": lexer_callback})

try:
        parse_tree = parser_global.parse(input)
        #print(parse_tree.pretty())
except UnexpectedCharacters as e:
        print(f"Error {e}", file=sys.stderr)
        sys.exit(21)
except UnexpectedToken as e:
        print(f"Error {e}", file=sys.stderr)
        sys.exit(22)
except Exception as e:
        print(f"Error {e}", file=sys.stderr)
        sys.exit(11)

### END OF INPUT FILE HANDLING ###


### SEMANTIC CHECKING ###

"""
Lark Visitor for semantic analysis
"""
class SemanticChecker(Visitor):
        def __init__(self):
                self.symbol_table = {}
                self.classes = set()
                self.reserved_words = {"self", "class", "super", "nil", "true", "false"}
                self.method_arity = {}
                self.run_found = False
                self.main_found = False

        def class_(self, tree):
                class_name = str(tree.children[0])
                parent_class = str(tree.children[1])
                self.classes.add(class_name)

                if class_name == "Main":
                        self.main_found = True

                if(tree.children[0] != "Main" and not self.main_found):
                        print(f"Error 31 - method Main is missing", file=sys.stderr)
                        sys.exit(31)

                for child in tree.children[2:]:
                        if child.data == "method":
                                self.method(child)

                method_names = []
                for child in tree.children[2:]:
                        if child.data == "method":
                                selector_node = child.children[0]
                                selector_name = selector_node.children[0].value
                                method_names.append(selector_name)

                if not self.run_found:
                        print(f"Error 31 - No 'run' method found", file=sys.stderr)
                        sys.exit(31)

                if parent_class != "Object" and parent_class not in self.classes:
                        print(f"Error 32 - Undefined parent class '{parent_class}'", file=sys.stderr)
                        sys.exit(32)


        def method(self, tree):
                method_name = tree.children[0].children[0].value
                param_count = 0

                selector_node = tree.children[0]
                selector_name = selector_node.children[0].value

                selector_tail = next(selector_node.find_data("selector_tail"), None)
                if selector_tail:
                        tail_parts = [child.value for child in selector_tail.children]
                        selector_name += "".join(tail_parts)

                if method_name in self.reserved_words:
                        print("Error 22 - reserved words cannot be used as variable names", file=sys.stderr)
                        sys.exit(22)

                if method_name != "run":
                        self.method_arity[method_name] = 0

                        method_block = tree.children[1]
                        block_par = next(method_block.find_data("block_par"), None) if method_block else None
                        param_count = len(block_par.children) if block_par else 0

                        self.method_arity[method_name] = param_count
                
                else:
                        self.run_found = True

                if tree.children[0].data != "selector":
                        print(f"Error 31", file=sys.stderr)
                        sys.exit(31)

                selector_node = tree.children[0]
                selector_name = selector_node.children[0].value

                block_content = next(tree.find_data("block_content"), None)

                if selector_name == "run":
                        if block_content and len(block_content.children) > 1:
                                print(f"Error 33 - run method cannot accept parameters", file=sys.stderr)
                                sys.exit(33)

        def block_par(self, tree):
                param_names = [param.value[1:] for param in tree.children]

                for name in param_names:
                        if name in self.reserved_words:
                                print("Error 22 - reserved words cannot be used as variable names", file=sys.stderr)
                                sys.exit(22)

                return param_names

        def block_stat(self, tree):
                var_name = str(tree.children[0])
                expr_node = tree.children[1]

                self.symbol_table[var_name] = expr_node

                if var_name in self.reserved_words:
                        print("Error 22 - reserved words cannot be used as variable names", file=sys.stderr)
                        sys.exit(22)

        def expr_base(self, tree):
                var_name = str(tree.children[0])
                if isinstance(tree.children[0], Token):
                        if tree.children[0].type == "ID":
                                if var_name not in self.symbol_table and var_name != "self":
                                        print(f"Error 32 - Use of uninitialized variable '{var_name}'", file=sys.stderr)
                                        sys.exit(32)

                class_name = str(tree.children[0])

                if class_name not in self.classes and class_name != "self":
                        print(f"Error 32 - Use of undeclared class '{class_name}'", file=sys.stderr)
                        sys.exit(32)

        def expr_sel(self, tree):
                method_name = tree.children[0].value
                method_expected_args = self.method_arity.get(method_name, None)
                method_args = 0

                for child in tree.children[1:]:
                        if isinstance(child, Tree):
                                method_args += 1

                print(f"\nInside expr_sel, method_name: {method_name}, method_expected_args: {method_expected_args}, method_args: {method_args}\n")

                if method_expected_args != method_args:
                        print(f"Error 33 - incorrect arity in method call", file=sys.stderr)
                        sys.exit(33)

        def finalize(self):
                if not self.main_found:
                        print(f"Error 31 - Class 'Main' is missing", file=sys.stderr)
                        sys.exit(31)

                if not self.run_found:
                        print(f"Error 31 - No 'run' method found", file=sys.stderr)
                        sys.exit(31)

        
semantic_checker = SemanticChecker()

for sub_tree in parse_tree.find_data("method"):
    semantic_checker.method(sub_tree)

semantic_visitor = semantic_checker.visit_topdown(parse_tree)

### END OF SEMANTIC CHECKING ###


### XML handling ###

"""
Lark Visitor for XML generating
"""
class XMLVisitor(Visitor):
        def __init__(self):
                self.root = ET.Element("program")
                self.root.set("language", "SOL25")
                if first_comment:
                        self.root.set("description", first_comment)
                """
                Dictionary for storing classes with their nested methods
                """
                self.class_hierarchy = {}
                self.par_cnt = 0
                self.arity_cnt = 0

        def class_(self, tree):
                class_name = str(tree.children[0])
                parent_name = str(tree.children[1])
                self.class_hierarchy[class_name] = {"methods": {}, "superclass": parent_name}
                
                class_el = ET.SubElement(self.root, "class")
                class_el.set("name", class_name)
                class_el.set("parent", parent_name)

                """
                Iterating through methods and subsequently blocks
                """
                for child in tree.children[2:]:
                        if child.data == "method":
                                selector_node = child.children[0]
                                method_name = selector_node.children[0].value
                                
                                selector_tail = next(selector_node.find_data("selector_tail"), None)
                                if selector_tail:
                                        method_name += "".join(child.value for child in selector_tail.children)
                                
                                self.class_hierarchy[class_name]["methods"][method_name] = True
                                
                                method_el = ET.SubElement(class_el, "method")
                                method_el.set("selector", method_name)
                                
                                for method_child in child.children[1:]:
                                        if method_child.data == "block":
                                                block_el = ET.SubElement(method_el, "block")
                                                
                                                block_content = next(method_child.find_data("block_content"), None)
                                                block_par = next(block_content.find_data("block_par"), None) if block_content else None

                                                self.arity_cnt = len(block_par.children) if block_par else 0

                                                """
                                                Setting the arity after the definition of block_par is necessary
                                                """
                                                block_el.set("arity", str(self.arity_cnt))

                                                if block_par:
                                                        for i, block_param in enumerate(block_par.children, start=1):
                                                                block_param_name = block_param.value[1:]
                                                                block_param_el = ET.SubElement(block_el, "parameter")
                                                                block_param_el.set("order", str(i))
                                                                block_param_el.set("name", block_param_name)

        """
        Final printing of XML tree
        """
        def get_xml(self):
                ET.indent(self.root)
                return ET.tostring(self.root, encoding="utf-8", xml_declaration=True).decode()

xml_visitor = XMLVisitor()
xml_tree = xml_visitor.visit_topdown(parse_tree)
print()
print(xml_visitor.get_xml())
print()

### END OF XML HANDLING ###