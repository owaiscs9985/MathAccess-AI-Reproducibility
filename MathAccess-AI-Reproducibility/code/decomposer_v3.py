"""Nested, source-span-aware LaTeX structural parser (experimental v3).

A deliberately bounded parser for the notation represented in MathAccess's
benchmark. It is not a complete TeX engine or computer algebra system.
It preserves hierarchy for common mathematical constructs and fails softly on
unsupported commands by retaining them as UnknownCommand nodes.
"""
from __future__ import annotations
import re
from typing import Any, Optional

TOKEN_RE = re.compile(r"\\[A-Za-z]+|\\.|[A-Za-z]|\d+(?:\.\d+)?|<=|>=|!=|\\\\|[{}()[\]|&,:;_^+\-=*/<>]")
FUNCTIONS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "ln", "log", "exp", "det", "tr", "max", "min"}
GREEK = {"alpha","beta","gamma","delta","epsilon","varepsilon","theta","vartheta","lambda","mu","nu","xi","pi","rho","sigma","tau","phi","varphi","chi","psi","omega","Gamma","Delta","Theta","Lambda","Xi","Pi","Sigma","Phi","Psi","Omega"}
OP_COMMANDS = {"cdot","times","div","pm","mp","leq","geq","neq","to","in","notin","approx","equiv","partial","nabla","infty"}
MATRIX_ENVS = {"matrix","pmatrix","bmatrix","Bmatrix","vmatrix","Vmatrix"}

class _Parser:
    def __init__(self, source: str):
        self.s = source.strip()
        self.tokens = [(m.group(), m.start(), m.end()) for m in TOKEN_RE.finditer(self.s)]
        self.i = 0
        # A vector accent provides local context that its symbol denotes a
        # vector-valued function (e.g. F in F_x and F_y).
        self.vector_function_symbols = set(re.findall(r"\\vec\s*\{\s*([A-Za-z])\s*\}", self.s))

    def node(self, typ: str, value: str, children=None, start=None, end=None, **meta):
        return {"type": typ, "value": value,
                "span": [start, end] if start is not None and end is not None else None,
                "children": list(children or []), "metadata": meta}

    def peek(self, offset=0):
        j = self.i + offset
        return self.tokens[j][0] if j < len(self.tokens) else None

    def pop(self):
        if self.i >= len(self.tokens): return None
        t = self.tokens[self.i]; self.i += 1; return t

    def balanced_group(self, open_tok="{", close_tok="}") -> Optional[tuple[str,int,int]]:
        if self.peek() != open_tok: return None
        first = self.pop(); depth = 1; inner=[]; last=first[2]
        while self.i < len(self.tokens):
            t = self.pop(); tok,a,b=t; last=b
            if tok == open_tok: depth += 1
            elif tok == close_tok:
                depth -= 1
                if depth == 0: return ("".join(x[0] for x in inner), first[1], b)
            inner.append(t)
        return ("".join(x[0] for x in inner), first[1], last)

    def read_atom_source(self) -> Optional[tuple[str,int,int]]:
        tok = self.peek()
        if tok is None: return None
        if tok in {"{", "("}:
            op=self.pop(); close="}" if op=="{" else ")"; depth=1; pieces=[]; end=self.tokens[self.i-1][2]
            while self.i < len(self.tokens):
                t=self.pop(); end=t[2]
                if t[0]==op: depth+=1
                elif t[0]==close:
                    depth-=1
                    if depth==0: break
                pieces.append(t[0])
            return ("".join(pieces), self.tokens[self.i-len(pieces)-2][1] if False else 0, end)
        t=self.pop(); return (t[0],t[1],t[2])

    def parse(self):
        children = [self.parse_chunk(self.tokens)] if self.tokens else []
        root=self.node("Equation", self.s, children, 0, len(self.s), parser_version="3.0-experimental")
        root["metadata"].update({"node_count": self.count(root), "max_depth": self.depth(root)})
        return root

    def parse_sequence(self, stop: set[str]):
        # Build a hierarchy using top-level operators as binary expression nodes.
        chunks=[]; ops=[]; current=[]; depth=0; env_depth=0
        while self.i < len(self.tokens):
            tok=self.peek()
            if tok in stop and depth==0 and env_depth==0: break
            if tok==r"\begin": env_depth+=1
            elif tok==r"\end": env_depth=max(0,env_depth-1)
            if tok in {"{","("}: depth+=1
            elif tok in {"}",")"}: 
                if depth==0 and tok in stop and env_depth==0: break
                depth=max(0,depth-1)
            if depth==0 and env_depth==0 and tok in {"+","-","=","<",">","<=",">=","!="} and current:
                chunks.append(self.parse_chunk(current)); current=[]; ops.append(self.pop())
            else:
                current.append(self.pop())
        if current: chunks.append(self.parse_chunk(current))
        if not chunks: return []
        # Fold operators left-to-right; operator precedence is intentionally
        # conservative here, with relation and additive operators retained.
        result=chunks[0]
        for (op,a,b), rhs in zip(ops,chunks[1:]):
            left_span=result.get("span") or [a,a]
            right_span=rhs.get("span") or [b,b]
            result=self.node("Operator", op, [result, self.node("OperatorToken",op,start=a,end=b), rhs], left_span[0], right_span[1], operator=op)
        return [result]

    def parse_chunk(self, toks):
        """Parse an expression using relation/additive/multiplicative precedence."""
        precedence = [
            {"=", "<", ">", "<=", ">=", "!="},
            {"+", "-"},
            {"*", "/", r"\cdot", r"\times", r"\div"},
        ]
        depth=0; env_depth=0; candidates=[]
        for idx, token in enumerate(toks):
            value=token[0]
            if value==r"\begin": env_depth+=1
            elif value==r"\end": env_depth=max(0,env_depth-1)
            if value in {"{","("}: depth+=1
            elif value in {"}",")"}: depth=max(0,depth-1)
            if depth==0 and env_depth==0 and any(value in level for level in precedence):
                # A leading sign is unary; do not split before an operand.
                if idx>0 and toks[idx-1][0] not in {"+","-","=","<",">","<=",">=","!=","*","/"}:
                    candidates.append((idx, value))
        chosen=None
        for level in precedence:
            matches=[x for x in candidates if x[1] in level]
            if matches:
                chosen=matches; break
        if chosen:
            chunks=[]; operators=[]; start=0
            for idx,value in chosen:
                if idx>start:
                    chunks.append(toks[start:idx]); operators.append(toks[idx]); start=idx+1
            if start<len(toks): chunks.append(toks[start:])
            if len(chunks)>=2 and len(operators)==len(chunks)-1:
                nodes=[self.parse_chunk(c) for c in chunks]
                result=nodes[0]
                for op_token,rhs in zip(operators,nodes[1:]):
                    ls=result.get("span") or [op_token[1],op_token[1]]
                    rs=rhs.get("span") or [op_token[2],op_token[2]]
                    result=self.node("Operator",op_token[0],[result,self.node("OperatorToken",op_token[0],start=op_token[1],end=op_token[2]),rhs],ls[0],rs[1],operator=op_token[0])
                return result
        return self._parse_items(toks)

    def _parse_items(self, toks):
        # Parse a token run recursively, preserving each construct's children.
        saved=self.tokens; old_i=self.i
        self.tokens=toks; self.i=0
        items=[]
        while self.i < len(self.tokens):
            item=self.parse_item()
            if item is not None: items.append(item)
        self.tokens=saved; self.i=old_i
        # Bind scripts to the immediately preceding base, preserving both base
        # and script payload in a nested node.
        bound=[]
        for item in items:
            if item.get("type") in {"Subscript", "Superscript"} and bound:
                base=bound.pop()
                item["children"] = [base] + item.get("children", [])
                base_span=base.get("span") or [item.get("span",[0,0])[0],item.get("span",[0,0])[0]]
                own_span=item.get("span") or base_span
                payload_span=item["children"][-1].get("span") or own_span
                item["span"]=[base_span[0],payload_span[1]]
                item["metadata"]["base_attached"] = True
                if item.get("type")=="Superscript" and base.get("type")=="Variable" and base.get("value")=="e":
                    bound.append(self.node("Function","e",[item],(base.get("span") or [0,0])[0],(item.get("span") or [0,0])[1],function="exp"))
                else:
                    bound.append(item)
            elif item.get("type")=="Group" and bound and bound[-1].get("type")=="Variable" and item.get("metadata",{}).get("delimiter")=="()":
                base=bound.pop()
                bound.append(self.node("Function",base.get("value",""),[item],(base.get("span") or [0,0])[0],(item.get("span") or [0,0])[1],function=base.get("value")))
            else:
                bound.append(item)
        # Convert paired vertical bars into an absolute-value function.
        # This bounded rule handles the common |expression| notation.
        abs_items=[]; j=0
        while j < len(bound):
            if bound[j].get("type") == "Operator" and bound[j].get("value") == "|":
                k=next((q for q in range(j+1,len(bound)) if bound[q].get("type")=="Operator" and bound[q].get("value")=="|"),None)
                if k is not None:
                    inner=bound[j+1:k]
                    if inner:
                        inner_node=inner[0] if len(inner)==1 else self.node("Sequence","absolute-value-content",inner,(inner[0].get("span") or [0,0])[0],(inner[-1].get("span") or [0,0])[1])
                        abs_items.append(self.node("Function","abs",[inner_node],(bound[j].get("span") or [0,0])[0],(bound[k].get("span") or [0,0])[1],function="abs",notation="vertical-bars"))
                        j=k+1; continue
            abs_items.append(bound[j]); j+=1
        bound=abs_items
        # A leading +/- is unary. Remaining adjacent atoms are represented as
        # implicit multiplication rather than an unstructured flat sequence.
        unary=[]; j=0
        while j < len(bound):
            if j == 0 and bound[j].get("type")=="Operator" and bound[j].get("value") in {"+","-"} and len(bound)>1:
                operand=bound[j+1]
                unary.append(self.node("Operator",bound[j].get("value"),[operand],(bound[j].get("span") or [0,0])[0],(operand.get("span") or [0,0])[1],operator=bound[j].get("value"),unary=True))
                j+=2
            else:
                unary.append(bound[j]); j+=1
        bound=unary
        if len(bound)>1:
            product=bound[0]
            for rhs in bound[1:]:
                ls=product.get("span") or [0,0]; rs=rhs.get("span") or ls
                product=self.node("ImplicitMultiplication","implicit*",[product,rhs],ls[0],rs[1],operator="implicit-multiplication",implicit=True)
            bound=[product]
        items=bound
        if len(items)==1: return items[0]
        if not items: return self.node("Empty","",[])
        return self.node("Sequence", "".join(t[0] for t in toks), items, toks[0][1], toks[-1][2])

    def take_group(self):
        if self.peek() not in {"{","("}: return None
        op_token=self.pop(); op=op_token[0]; close="}" if op=="{" else ")"; start=op_token[1]; inner=[]; level=1
        while self.i < len(self.tokens):
            t=self.pop()
            if t[0]==op: level+=1
            elif t[0]==close:
                level-=1
                if level==0: return inner,start,t[2],op,close
            inner.append(t)
        return inner,start,(inner[-1][2] if inner else start),op,close

    def parse_item(self):
        t=self.pop()
        if t is None: return None
        tok,a,b=t
        # Environments (matrix and cases)
        if tok == r"\begin" and self.peek()=="{":
            grp=self.take_group(); env="".join(x[0] for x in grp[0]) if grp else ""
            endcmd=None
            # consume until matching end{env}
            content=[]
            while self.i < len(self.tokens):
                if self.peek()==r"\end" and self.peek(1)=="{":
                    self.pop(); eg=self.take_group(); endcmd="".join(x[0] for x in eg[0]) if eg else ""
                    break
                content.append(self.pop())
            rows=self.split_tokens(content,r"\\")
            row_nodes=[]
            for ri,row in enumerate(rows):
                cells=self.split_tokens(row,"&")
                cell_nodes=[self.parse_chunk(c) for c in cells if c]
                row_nodes.append(self.node("MatrixRow" if env in MATRIX_ENVS else "CaseRow", "row", cell_nodes, row[0][1] if row else a, row[-1][2] if row else b, row_index=ri))
            typ="Matrix" if env in MATRIX_ENVS else "Cases" if env=="cases" else "Environment"
            return self.node(typ,env,row_nodes,a,(content[-1][2] if content else b),environment=env)
        # Fractions and derivative fractions
        if tok in {r"\frac",r"\dfrac",r"\tfrac",r"\cfrac"}:
            num=self.take_group(); den=self.take_group()
            if num and den:
                n=self.parse_chunk(num[0]); d=self.parse_chunk(den[0])
                frac=self.node("Fraction",tok,[self.node("Numerator","numerator",[n],num[1],num[2]),self.node("Denominator","denominator",[d],den[1],den[2])],a,den[2])
                # Detect differential fractions from the numerator and
                # denominator independently. A broad word-boundary search
                # for the letter "d" incorrectly classified ordinary
                # fractions containing a variable named d (e.g. (a-b)/(c+d)).
                num_text="".join(t[0] for t in num[0]).strip()
                den_text="".join(t[0] for t in den[0]).strip()
                def starts_with_differential(text):
                    return bool(re.match(r"^d(?:\s*\^\s*(?:\{[^}]+\}|\d+))?\s*(?:[A-Za-z]|\\\\[A-Za-z]+)", text))
                partial_notation = r"\partial" in num_text or r"\partial" in den_text
                ordinary_differential = (
                    starts_with_differential(num_text) and starts_with_differential(den_text)
                ) or (num_text == "d" and starts_with_differential(den_text))
                raw=self.s[a:den[2]] if den[2] <= len(self.s) else ""
                if partial_notation or ordinary_differential:
                    # In differential notation, the dependent symbol in the
                    # numerator is the function being differentiated. Preserve
                    # its Variable leaf while explicitly typing the function.
                    def promote_vector_symbol(node):
                        # Promote F only when the numerator explicitly accents
                        # it as a vector field. Do not turn Jacobian variables
                        # inside a parenthesized tuple into Function nodes.
                        if node.get("type") == "Accent" and node.get("metadata", {}).get("command") == "vec":
                            for idx, child in enumerate(node.get("children", [])):
                                if child.get("type") == "Variable" and child.get("value") in self.vector_function_symbols:
                                    node["children"][idx] = self.node("Function", child.get("value", ""), [child], *(child.get("span") or [None,None]), function=child.get("value"), vector_field=True)
                                    return True
                        if node.get("type") == "Variable" and node.get("value") in self.vector_function_symbols:
                            return False
                        for child in node.get("children", []):
                            if promote_vector_symbol(child): return True
                        return False
                    # A single dependent symbol in the numerator (e.g. ∂f)
                    # is the function being differentiated. A parenthesized
                    # tuple (e.g. ∂(u,v)) remains a Group of variables.
                    if n.get("type") == "Variable" and n.get("value") in {"f", "g", "h"}:
                        child=n
                        n=self.node("Function",child.get("value",""),[child],*(child.get("span") or [None,None]),function=child.get("value"),differentiated_symbol=True)
                        frac["children"][0]["children"]=[n]
                    elif n.get("type") != "Group":
                        # In forms such as ∂f and ∂²f, the dependent symbol
                        # occurs inside an implicit-product subtree. Promote
                        # the first variable there, but never infer a function
                        # from a parenthesized tuple such as (u,v).
                        def promote_differentiated_symbol(node):
                            if node.get("type") == "Group":
                                return False
                            for idx, child in enumerate(node.get("children", [])):
                                if child.get("type") == "Variable" and child.get("value") in {"f", "g", "h"}:
                                    node["children"][idx]=self.node("Function",child.get("value",""),[child],*(child.get("span") or [None,None]),function=child.get("value"),differentiated_symbol=True)
                                    return True
                                if promote_differentiated_symbol(child):
                                    return True
                            return False
                        promote_differentiated_symbol(n)
                        promote_vector_symbol(n)
                    else:
                        promote_vector_symbol(n)
                    return self.node("Derivative",raw,[frac],a,den[2],notation="fractional")
                return frac
        if tok==r"\sqrt":
            index=None
            if self.peek()=="[":
                self.pop(); ix=[]
                while self.i<len(self.tokens) and self.peek()!="]": ix.append(self.pop())
                if self.peek()=="]": self.pop()
                index=self.parse_chunk(ix) if ix else None
            g=self.take_group()
            if g: return self.node("Root",tok,([index] if index else [])+[self.node("Radicand","radicand",[self.parse_chunk(g[0])],g[1],g[2])],a,g[2])
        if tok in {r"\int",r"\iint",r"\iiint",r"\oint",r"\sum",r"\lim"}:
            typ="Integral" if tok in {r"\int",r"\iint",r"\iiint",r"\oint"} else "Sum" if tok==r"\sum" else "Limit"
            kids=[]
            while self.peek() in {"_","^"}:
                mark=self.pop(); g=self.take_group()
                if g:
                    payload=self.parse_chunk(g[0]); kids.append(self.node("Subscript" if mark[0]=="_" else "Superscript",mark[0],[payload],mark[1],g[2]))
                elif self.i < len(self.tokens):
                    payload=self.parse_item(); ps=payload.get("span") or [mark[2],mark[2]]
                    kids.append(self.node("Subscript" if mark[0]=="_" else "Superscript",mark[0],[payload],mark[1],ps[1]))
            # The remaining expression is the body of the operator. Parsing it
            # as a subtree preserves exponent/function/fraction structure.
            if self.i<len(self.tokens):
                remainder=self.tokens[self.i:]
                self.i=len(self.tokens)
                body=self.parse_chunk(remainder)
                if body:
                    bs=body.get("span") or [b,b]
                    kids.append(self.node("Body","body",[body],bs[0],bs[1]))
            end_span=(kids[-1].get("span") or [None,b])[1]
            return self.node(typ,tok,kids,a,end_span)
        # Differential command itself is a derivative cue; avoid standalone node for each partial.
        if tok==r"\partial":
            return self.node("DerivativeOperator",tok,[],a,b)
        # scripts attach to preceding base in a sequence via pending base handling
        if tok in {"_","^"}:
            g=self.take_group()
            payload=self.parse_chunk(g[0]) if g else (self.parse_item() if self.i<len(self.tokens) else self.node("Empty",""))
            return self.node("Subscript" if tok=="_" else "Superscript",tok,[payload] if payload else [],a,(g[2] if g else b))
        # Parenthesized/braced group
        if tok in {"(","{"}:
            close=")" if tok=="(" else "}"
            inner=[]; level=1; end=b
            while self.i<len(self.tokens):
                q=self.pop(); end=q[2]
                if q[0]==tok: level+=1
                elif q[0]==close:
                    level-=1
                    if level==0: break
                inner.append(q)
            typ="Group"
            return self.node(typ,tok+"..."+close,[self.parse_chunk(inner)] if inner else [],a,end,delimiter=tok+close)
        if tok.startswith("\\"):
            cmd=tok[1:]
            if cmd in FUNCTIONS:
                arg=None
                if self.peek() in {"{","("}: 
                    g=self.take_group(); arg=self.parse_chunk(g[0]) if g else None; end=g[2] if g else b
                elif self.i < len(self.tokens):
                    next_item=self.parse_item(); arg=next_item; end=(next_item.get("span") or [None,b])[1]
                else: end=b; arg=None
                return self.node("Function",tok,[arg] if arg else [],a,end,function=cmd)
            if cmd in GREEK: return self.node("Variable",tok,[],a,b,symbol=cmd)
            if cmd in OP_COMMANDS: return self.node("Operator",tok,[],a,b,operator=cmd)
            if cmd in {"vec","hat","bar","mathbf","mathrm","mathit","overline","underline","mathbb","mathcal","mathfrak"}:
                g=self.take_group(); child=self.parse_chunk(g[0]) if g else None
                return self.node("Accent" if cmd in {"vec","hat","bar","overline","underline"} else "Formatting",tok,[child] if child else [],a,g[2] if g else b,command=cmd)
            return self.node("UnknownCommand",tok,[],a,b,command=cmd)
        if tok.isdigit() or re.fullmatch(r"\d+(?:\.\d+)?",tok): return self.node("Number",tok,[],a,b)
        if re.fullmatch(r"[A-Za-z]",tok):
            if self.peek()=="(":
                g=self.take_group()
                arg=self.parse_chunk(g[0]) if g else None
                return self.node("Function",tok,[arg] if arg else [],a,g[2] if g else b,function=tok)
            if tok in self.vector_function_symbols:
                return self.node("Function",tok,[],a,b,function=tok,vector_field=True)
            return self.node("Variable",tok,[],a,b,symbol=tok)
        if tok in {"+","-","=","*","/","<",">","<=",">=","!=","&",",",":","|"}:
            return self.node("Operator",tok,[],a,b,operator=tok)
        return self.node("Token",tok,[],a,b)

    @staticmethod
    def split_tokens(tokens, delimiter):
        out=[[]]; depth=0; i=0
        while i<len(tokens):
            t=tokens[i]
            if t[0] in {"{","("}: depth+=1
            elif t[0] in {"}",")"}: depth=max(0,depth-1)
            if depth==0 and t[0]==delimiter:
                out.append([])
            else: out[-1].append(t)
            i+=1
        return out

    @staticmethod
    def count(n): return 1+sum(_Parser.count(c) for c in n.get("children",[]))
    @staticmethod
    def depth(n): return 1+max((_Parser.depth(c) for c in n.get("children",[])),default=0)


def decompose(latex: str) -> dict[str, Any]:
    return _Parser(latex).parse()


def collect_types(ast: dict[str, Any]) -> set[str]:
    result=set()
    def walk(n):
        t=n.get("type")
        if t and t not in {"Equation","Sequence","Body","Numerator","Denominator","MatrixRow","CaseRow","Radicand","Accent","Formatting","Token","OperatorToken","DerivativeOperator","ImplicitMultiplication","Empty","UnknownCommand"}:
            result.add(t)
        for c in n.get("children",[]): walk(c)
    walk(ast); return result


def validate_tree(ast: dict[str, Any]) -> list[str]:
    """Basic structural invariants: child arrays, valid spans, no cycles."""
    errors=[]; seen=set()
    def walk(n,parent_span=None):
        if id(n) in seen: errors.append("cycle or shared node reference"); return
        seen.add(id(n))
        if not isinstance(n.get("children"),list): errors.append(f"{n.get('type')}: children is not a list")
        span=n.get("span")
        if span is not None:
            if len(span)!=2 or span[0]<0 or span[1]<span[0]: errors.append(f"{n.get('type')}: invalid span {span}")
        for c in n.get("children",[]):
            child_span=c.get("span")
            if span is not None and child_span is not None and not (span[0] <= child_span[0] and child_span[1] <= span[1]):
                errors.append(f"{n.get('type')}: child span {child_span} outside parent span {span}")
            walk(c,span)
    walk(ast); return errors
