"""Palavras reservadas e tabelas auxiliares de Object Pascal."""

RESERVED = frozenset(
    """
    and array as asm begin case class const constructor destructor dispinterface div do downto
    else end except exports file finalization finally for function goto if implementation in
    inherited initialization inline interface is label library mod not object of or out packed
    procedure program property raise record repeat resourcestring set shl shr string then
    threadvar to try type unit until uses var while with xor
    """.split()
) - {"inline"}

# Diretivas que seguem ';' no cabeçalho de rotinas/métodos
ROUTINE_DIRECTIVES = frozenset(
    """
    abstract assembler cdecl deprecated dispid dynamic experimental export external far final
    forward inline message near overload override pascal platform register reintroduce safecall
    static stdcall varargs virtual winapi unsafe
    """.split()
)

PROPERTY_WORDS = frozenset(
    "read write stored default nodefault index implements readonly writeonly dispid".split()
)

ROUTINE_WORDS = frozenset(["procedure", "function", "constructor", "destructor", "operator"])
SECTION_WORDS = frozenset(["var", "const", "type", "label", "resourcestring", "threadvar", "uses", "exports"])
VISIBILITY_WORDS = frozenset(["private", "public", "protected", "published", "automated", "strict"])
UNIT_PART_WORDS = frozenset(["interface", "implementation", "initialization", "finalization"])

# Palavras reservadas após as quais '(' leva um espaço: "if (x)", "not (y)"
SPACE_BEFORE_PAREN = frozenset(
    """
    if while until not and or xor in is as then do else case of to downto div mod shl shr with
    for raise
    """.split()
)
SPACE_BEFORE_BRACKET = frozenset("in of is as then do else and or not xor to downto case".split())

STD_TYPES = {
    n.lower(): n
    for n in """
    Integer Cardinal Int64 UInt64 Byte Word LongWord LongInt SmallInt ShortInt NativeInt NativeUInt
    Boolean Char AnsiChar WideChar PChar PAnsiChar PWideChar AnsiString WideString UnicodeString
    ShortString Single Double Real Extended Currency Variant OleVariant Pointer TObject TDateTime
    """.split()
}
CONSTS = {"true": "True", "false": "False", "nil": "nil"}

BINARY_OPS = frozenset(["+", "-", "*", "/", "=", "<>", "<", ">", "<=", ">=", "><", "**"])
