#!/usr/bin/env python3
"""Conservative, offline C# subset -> Godot 4 GDScript. Python 3.10+."""
from __future__ import annotations
import argparse
import json
import re
import sys
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


class Unsupported(Exception):
    def __init__(self, line, reason):
        self.line, self.reason = line, reason
        super().__init__(f"line {line}: {reason}")


@dataclass(frozen=True)
class Token:
    value: str
    line: int


LEX = re.compile(r'(?P<skip>\s+|//[^\n]*|/\*[\s\S]*?\*/)|(?P<str>"(?:[^"\\\n]|\\.)*")|(?P<num>(?:\d+\.\d+|\d+)(?:[eE][+-]?\d+)?[fFdD]?)|(?P<id>[A-Za-z_][A-Za-z_0-9]*)|(?P<op>==|!=|<=|>=|&&|\|\||\+=|-=|\*=|/=|\+\+|--|[{}();,:.=+*/%!<>\-])')
IDENT = re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')
TYPES = {'int': 'int', 'float': 'float', 'double': 'float', 'bool': 'bool', 'string': 'String', 'void': 'void'}
NUMERIC = {'int', 'float', 'double'}
DEFAULT = {'int': '0', 'float': '0.0', 'double': '0.0', 'bool': 'false', 'string': 'null'}
LIFECYCLE = {'Start': '_ready', 'Update': '_process', 'FixedUpdate': '_physics_process'}
UNMAPPED_CALLBACKS = {'Awake','OnEnable','OnDisable','OnDestroy','LateUpdate','OnGUI','OnApplicationQuit','OnApplicationPause','OnApplicationFocus','OnValidate','Reset'}
PREC = {'||': 1, '&&': 2, '==': 3, '!=': 3, '<': 4, '<=': 4, '>': 4, '>=': 4, '+': 5, '-': 5, '*': 6, '/': 6, '%': 6}


def tokenize(s):
    out, pos, line = [], 0, 1
    while pos < len(s):
        m = LEX.match(s, pos)
        if not m:
            raise Unsupported(line, 'unsupported token or syntax')
        v = m.group()
        if m.lastgroup != 'skip':
            out.append(Token(v, line))
        line += v.count('\n')
        pos = m.end()
    return out + [Token('<eof>', line)]


class Reader:
    def __init__(self, tokens):
        self.ts, self.i = tokens, 0
    def peek(self):
        return self.ts[self.i].value
    def take(self):
        t = self.ts[self.i]
        if t.value == '<eof>':
            self.fail('unexpected end of input')
        self.i += 1
        return t.value
    def accept(self, s):
        if self.peek() == s:
            self.take()
            return True
        return False
    def need(self, s):
        if not self.accept(s):
            self.fail(f'expected {s!r}; unsupported syntax')
    def fail(self, why):
        raise Unsupported(self.ts[self.i].line, why)
    def ident(self):
        if not IDENT.fullmatch(self.peek()) or self.peek() in TYPES or self.peek() in {'true','false','null','if','else','while','return','class','new','this','using','namespace','public','private','protected','static','var','for','break','continue','switch','throw','void','base'}:
            self.fail('expected simple identifier')
        return self.take()
    def typ(self, allow_void=False):
        t = self.peek()
        if t not in TYPES or (t == 'void' and not allow_void):
            self.fail('unsupported type (only scalar built-in types supported)')
        return self.take()
    def section(self, closing):
        start, depth = self.i, 0
        while self.peek() != '<eof>':
            v = self.peek()
            if depth == 0 and v == closing:
                result = self.ts[start:self.i] + [Token('<eof>', self.ts[self.i].line)]
                self.take()
                return result
            if v == '{': depth += 1
            if v == '}': depth -= 1
            self.take()
        self.fail('unterminated section')


@dataclass
class Method:
    name: str
    typ: str
    params: dict
    body: list


@dataclass
class Expr:
    code: str
    typ: str


def compatible(target, src):
    return target == src or target in {'float','double'} and src in NUMERIC and not (target == 'float' and src == 'double')


def cast_to(e, t):
    return f'float({e.code})' if t in {'float','double'} and e.typ == 'int' else e.code


class Body(Reader):
    def __init__(self, tokens, fields, methods, method=None, mono=False):
        super().__init__(tokens)
        self.fields, self.methods, self.method, self.mono = fields, methods, method, mono
        self.locals = dict(method.params) if method else {}
        self.declared = set(self.locals)
    def variable(self, name, field_only=False):
        if not field_only and name in self.locals:
            return Expr('v_' + name, self.locals[name])
        if name in self.fields and self.method is not None:
            return Expr('self.v_' + name, self.fields[name])
        self.fail('unresolved variable or field initializer dependency')
    def args(self):
        self.need('(')
        args = []
        if not self.accept(')'):
            while True:
                args.append(self.expr())
                if self.accept(')'): break
                self.need(',')
        return args
    def atom(self):
        v = self.peek()
        if self.accept('('):
            e = self.expr(); self.need(')')
            return Expr(f'({e.code})', e.typ)
        if v in ('!', '-', '+'):
            self.take(); e = self.atom()
            if v == '!' and e.typ == 'bool': return Expr(f'(not {e.code})', 'bool')
            if v in ('-', '+') and e.typ in NUMERIC: return Expr(f'({v}{e.code})', e.typ)
            self.fail('unsupported unary operand')
        if v in ('true','false'):
            self.take(); return Expr(v,'bool')
        if v.startswith('"'):
            self.take()
            try: value = json.loads(v)
            except ValueError: self.fail('unsupported string escape')
            if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value): self.fail('unsupported surrogate in string')
            return Expr(json.dumps(value, ensure_ascii=False), 'string')
        if v[0:1].isdigit():
            self.take(); suffix = v[-1].lower()
            t = 'float' if suffix == 'f' else 'double' if suffix == 'd' or '.' in v or 'e' in v.lower() else 'int'
            n = v[:-1] if suffix in ('f','d') else v
            if t == 'int':
                if int(n) > 2147483647: self.fail('integer literal outside supported range')
                n = str(int(n))
            elif '.' not in n and 'e' not in n.lower(): n += '.0'
            return Expr(n, t)
        name = self.ident() if v != 'this' else self.take()
        if self.accept('.'):
            member = self.ident()
            if name == 'this':
                if self.peek() == '(':
                    return self.call(member, self.args())
                return self.variable(member, True)
            if not self.mono or self.method is None: self.fail('Unity API outside MonoBehaviour method')
            if name == 'Time' and member == 'deltaTime' and self.method.name in ('Update','FixedUpdate'):
                return Expr('delta', 'float')
            if name == 'Debug' and member == 'Log':
                a = self.args()
                if len(a) != 1 or a[0].typ == 'void': self.fail('Debug.Log requires one scalar argument')
                return Expr(f'print({a[0].code})', 'void')
            self.fail('unsupported member access or Unity API')
        if self.peek() == '(':
            return self.call(name, self.args())
        return self.variable(name)
    def call(self, name, args):
        if self.method is None or name not in self.methods or self.mono and name in LIFECYCLE:
            self.fail('unsupported or unresolved method call')
        m = self.methods[name]
        if len(args) != len(m.params) or not all(compatible(t,a.typ) for t,a in zip(m.params.values(),args)):
            self.fail('method argument mismatch')
        return Expr('fn_'+name+'('+', '.join(cast_to(a,t) for t,a in zip(m.params.values(),args))+')',m.typ)
    def binary(self, lhs, op, rhs):
        a,b=lhs.typ,rhs.typ
        if a == b == 'bool' and op in ('&&','||','==','!='):
            t='bool'
        elif a == b == 'string' and op in ('+','==','!='):
            t='string' if op=='+' else 'bool'
        elif a in NUMERIC and b in NUMERIC and op not in ('&&','||'):
            t='double' if 'double' in (a,b) else 'float' if 'float' in (a,b) else 'int'
            if op == '%' and t != 'int': self.fail('floating-point remainder unsupported')
            if op in ('==','!=','<','>','<=','>='): t='bool'
        else: self.fail('unsupported binary operand types')
        op = {'&&':'and','||':'or'}.get(op,op)
        return Expr(f'({lhs.code} {op} {rhs.code})',t)
    def expr(self, min_prec=1):
        left = self.atom()
        while PREC.get(self.peek(),0) >= min_prec:
            op = self.take(); right = self.expr(PREC[op]+1)
            left = self.binary(left,op,right)
        return left
    def typed_expr(self,t):
        e=self.expr()
        if not compatible(t,e.typ): self.fail('assignment or return type mismatch')
        return cast_to(e,t)
    def suite(self, indent, end='<eof>'):
        lines=[]
        while self.peek()!=end:
            if self.peek()=='<eof>': self.fail('unclosed body')
            lines.extend(self.statement(indent))
        return lines or ['\t'*indent+'pass']
    def block(self, indent):
        self.need('{'); old=dict(self.locals)
        lines=self.suite(indent,'}'); self.need('}'); self.locals=old
        return lines
    def statement(self, indent):
        p='\t'*indent; v=self.peek()
        if v in ('if','while'):
            self.take(); self.need('('); e=self.expr(); self.need(')')
            if e.typ!='bool': self.fail('condition must be bool')
            out=[p+f'{v} {e.code}:']+self.block(indent+1)
            if v=='if' and self.accept('else'):
                out+=[p+'else:']+self.block(indent+1)
            return out
        if self.accept('return'):
            if self.method.typ=='void':
                self.need(';'); return [p+'return']
            result=self.typed_expr(self.method.typ); self.need(';');return [p+'return '+result]
        if v in TYPES:
            t=self.typ(); name=self.ident()
            if name in self.declared: self.fail('duplicate or shadowed local not supported')
            self.need('='); e=self.typed_expr(t); self.need(';')
            self.locals[name]=t; self.declared.add(name)
            return [p+f'var v_{name}: {TYPES[t]} = {e}']
        # Only direct variable writes or standalone void calls are allowed.
        old=self.i; explicit=self.accept('this')
        if explicit: self.need('.')
        name=self.peek()
        if IDENT.fullmatch(name):
            self.take(); op=self.peek()
            if op in ('=','+=','-=','*=','/=','++','--'):
                self.take(); dest=self.variable(name,explicit)
                if op in ('++','--'):
                    if dest.typ not in NUMERIC: self.fail('increment requires numeric variable')
                    code=dest.code+(' += 1' if op=='++' else ' -= 1')
                elif op=='=': code=dest.code+' = '+self.typed_expr(dest.typ)
                else:
                    src=self.expr(); e=self.binary(dest,op[0],src)
                    if not compatible(dest.typ,e.typ): self.fail('compound narrowing conversion unsupported')
                    code=dest.code+' = '+cast_to(e,dest.typ)
                self.need(';'); return [p+code]
        self.i=old; e=self.expr(); self.need(';')
        if e.typ!='void': self.fail('non-void expression statement unsupported')
        return [p+e.code]


def convert(source):
    r=Reader(tokenize(source)); namespace=False
    while r.accept('using'):
        if r.take() not in ('System','UnityEngine'): r.fail('unsupported using directive')
        r.need(';')
    if r.accept('namespace'):
        r.ident()
        while r.accept('.'): r.ident()
        r.need('{'); namespace=True
    r.accept('public'); r.need('class'); r.ident()
    mono=False
    # Colon is tokenized separately by the lexer below.
    if r.accept(':'):
        r.need('MonoBehaviour'); mono=True
    r.need('{'); fields={}; raw_fields={}; methods={}
    while not r.accept('}'):
        modifier = r.take() if r.peek() in ('public','private','protected','internal') else None
        t=r.typ(True); name=r.ident()
        if name in fields or name in methods: r.fail('duplicate member or overload unsupported')
        if r.accept('('):
            params={}
            if not r.accept(')'):
                while True:
                    pt=r.typ(); pn=r.ident()
                    if pn in params: r.fail('duplicate parameter')
                    params[pn]=pt
                    if r.accept(')'):break
                    r.need(',')
            if mono and (name in UNMAPPED_CALLBACKS or name.startswith(('OnCollision','OnTrigger','OnMouse','OnPointer'))): r.fail('Unity callback has no supported lifecycle mapping')
            if mono and name in LIFECYCLE and (t!='void' or params): r.fail('unsupported lifecycle signature')
            r.need('{'); methods[name]=Method(name,t,params,r.section('}'))
        else:
            if t=='void':r.fail('void field')
            if t=='string' and r.peek()==';': r.fail('uninitialized C# string is null, unlike Godot String')
            init=r.section(';') if r.accept('=') else None
            if init is None:r.need(';')
            fields[name]=t; raw_fields[name]=(init,modifier=='public')
    if namespace:r.need('}')
    if r.peek()!='<eof>':r.fail('multiple declarations not supported')
    out=['# Generated by cs2gd; review engine and numeric semantics.', 'extends '+('Node' if mono else 'RefCounted'),'']
    for name,t in fields.items():
        raw,public=raw_fields[name]
        if raw is None:e=DEFAULT[t]
        else:
            b=Body(raw,fields,methods,mono=mono); e=b.typed_expr(t)
            if b.peek()!='<eof>': b.fail('unexpected initializer syntax')
        # Public Unity field metadata is not automatically mapped into scenes.
        out.append((' @export'.strip()+' ' if mono and public else '')+f'var v_{name}: {TYPES[t]} = {e}')
    for name,m in methods.items():
        b=Body(m.body,fields,methods,m,mono)
        fn=LIFECYCLE.get(name,'fn_'+name) if mono else 'fn_'+name
        args=', '.join(f'v_{n}: {TYPES[t]}' for n,t in m.params.items())
        if fn in ('_process','_physics_process'):args='delta: float'
        out+=['',f'func {fn}({args}) -> {TYPES[m.typ]}:']+b.suite(1)
    return '\n'.join(out)+'\n'


def check_godot(code, godot):
    # Parse only: never execute translated user code. Standalone files only.
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root/'project.godot').write_text('[application]\nconfig/name="TranslationCheck"\n[rendering]\nrenderer/rendering_method="gl_compatibility"\n', encoding='utf-8')
        (root/'candidate.gd').write_text(code, encoding='utf-8')
        try:
            p = subprocess.run([godot,'--headless','--path',str(root),'--check-only','--script','res://candidate.gd'], capture_output=True, text=True, timeout=30)
        except subprocess.TimeoutExpired:
            raise Unsupported(1,'Godot syntax validation timed out')
        if p.returncode != 0 or 'SCRIPT ERROR' in p.stderr or 'Parse Error' in p.stderr:
            raise Unsupported(1,'generated GDScript rejected by Godot parser')


def batch(src, dst, godot=None):
    src=src.resolve(); dst=dst.resolve()
    if not src.exists(): raise ValueError('input does not exist')
    if dst.exists() or src==dst or src.is_dir() and src in dst.parents:
        raise ValueError('output must be a new directory outside the input tree')
    paths=[src] if src.is_file() else sorted(src.rglob('*.cs'))
    if not paths or any(p.suffix!='.cs' for p in paths): raise ValueError('no .cs input files')
    base=src.parent if src.is_file() else src
    dst.mkdir(parents=True); report=[]
    for path in paths:
        rel=path.relative_to(base); row={'file':rel.as_posix()}
        try:
            if path.is_symlink() or not path.resolve().is_relative_to(base.resolve()): raise Unsupported(1,'symlink input rejected')
            if path.stat().st_size>2_000_000:raise Unsupported(1,'source exceeds 2 MB per file')
            result=convert(path.read_text(encoding='utf-8-sig'))
            if godot: check_godot(result, godot)
            target=dst/rel.with_suffix('.gd'); target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('x',encoding='utf-8') as f:f.write(result)
            row.update(status='translated', output=target.relative_to(dst).as_posix(), godot_checked=bool(godot))
        except Unsupported as err:row.update(status='unsupported',line=err.line,reason=err.reason)
        except (UnicodeError,OSError,RecursionError,ValueError) as err:row.update(status='error',reason=type(err).__name__)
        report.append(row)
    ok=sum(r['status']=='translated' for r in report)
    summary={'files':len(report),'translated':ok,'not_translated':len(report)-ok,'results':report}
    (dst/'report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{ok}/{len(report)} translated; {len(report)-ok} blocked. Report: {dst/"report.json"}')
    return 0 if ok==len(report) else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path,help='Authorized C# file or folder');p.add_argument('output',type=Path,help='New output directory')
    p.add_argument('--check', action='store_true', help='Require Godot 4 parser validation for each output (no execution)')
    a=p.parse_args()
    godot=shutil.which('godot') if a.check else None
    if a.check and not godot: p.error('--check requires godot on PATH')
    try:return batch(a.source,a.output,godot)
    except (ValueError,OSError) as e:print(e,file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
