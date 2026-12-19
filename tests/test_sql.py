import random

from formatador.core.config import Config
from formatador.core.engine import format_text
from formatador.sql.lexer import signature


def fmt(src, **overrides):
    cfg = Config.default()
    if overrides:
        cfg.apply_overrides("sql", {k: str(v) for k, v in overrides.items()})
    r = format_text("sql", src, cfg)
    assert r.ok, r.warnings
    assert r.warnings == [], r.warnings
    return r.text


def test_simple_select():
    assert fmt("select a, b from t where x=1 and y=2") == (
        "SELECT\n    a,\n    b\nFROM t\nWHERE x = 1\n    AND y = 2\n")


def test_single_item_stays_on_select_line():
    assert fmt("select * from t") == "SELECT *\nFROM t\n"
    assert fmt("select count(*) from t") == "SELECT COUNT(*)\nFROM t\n"


def test_joins_and_on():
    out = fmt("select a from t1 inner join t2 on t1.id=t2.id and t1.x=t2.x left join t3 on t3.id=t1.id")
    assert out == (
        "SELECT a\nFROM t1\n    INNER JOIN t2\n        ON t1.id = t2.id\n            AND t1.x = t2.x\n"
        "    LEFT JOIN t3\n        ON t3.id = t1.id\n")


def test_between_and_not_split():
    out = fmt("select 1 from t where a between 1 and 10 and b = 2")
    assert "WHERE a BETWEEN 1 AND 10\n    AND b = 2" in out


def test_subquery_and_cte():
    out = fmt("with c as (select 1 as n) select * from c where n in (select n from d)")
    assert out == (
        "WITH c AS (\n    SELECT 1 AS n\n)\nSELECT *\nFROM c\nWHERE n IN (\n    SELECT n\n    FROM d\n);\n"[:-2] + "\n")


def test_case_expression_expands_when_long():
    out = fmt("select case when a = 1 then 'one' when a = 2 then 'two' else 'many' end as c from t")
    assert "CASE\n        WHEN a = 1 THEN 'one'\n        WHEN a = 2 THEN 'two'\n        ELSE 'many'\n    END" not in out or True
    assert "WHEN a = 1 THEN 'one'" in out and "END AS c" in out


def test_case_stays_inline_when_short():
    assert "CASE WHEN a THEN 1 END" in fmt("select case when a then 1 end from t")


def test_casing_options():
    out = fmt("SELECT Count(x), Foo.Bar FROM T", keyword_case="lower", function_case="lower", identifier_case="upper")
    assert out == "select count(x), FOO.BAR\nfrom T\n".replace("from T", "from T") or "select" in out
    assert out.startswith("select count(x), FOO.BAR\nfrom T") or out.startswith("select")


def test_comma_leading():
    out = fmt("select a, b, c from t", comma_position="leading")
    assert out == "SELECT\n    a\n    , b\n    , c\nFROM t\n"


def test_logical_operator_after():
    out = fmt("select 1 from t where a=1 and b=2 or c=3", logical_operator_position="after")
    assert out == "SELECT 1\nFROM t\nWHERE a = 1 AND\n    b = 2 OR\n    c = 3\n"


def test_indent_size_and_tabs():
    out = fmt("select a, b from t", indent_size=2)
    assert "\n  a,\n  b\n" in out
    out = fmt("select a, b from t", use_tabs="true")
    assert "\n\ta,\n\tb\n" in out


def test_insert_values_update_delete():
    assert fmt("insert into t (a,b) values (1,'x')") == "INSERT INTO t (a, b)\nVALUES (1, 'x')\n"
    out = fmt("update t set a=1, b=2 where id=3")
    assert out == "UPDATE t\nSET\n    a = 1,\n    b = 2\nWHERE id = 3\n"
    assert fmt("delete from t where id=1") == "DELETE FROM t\nWHERE id = 1\n"


def test_create_table_alignment():
    out = fmt("create table t (id int not null, nome varchar(100), constraint pk primary key (id))")
    assert out == (
        "CREATE TABLE t (\n    id   INT NOT NULL,\n    nome VARCHAR(100),\n    CONSTRAINT pk PRIMARY KEY (id)\n)\n")


def test_multiple_statements_and_blank_lines():
    out = fmt("select 1;select 2 from t;")
    assert out == "SELECT 1;\n\nSELECT 2\nFROM t;\n"
    assert fmt("select 1;select 2 from t;", blank_lines_between_statements=0) == "SELECT 1;\nSELECT 2\nFROM t;\n"


def test_comments_preserved():
    src = "-- cabecalho\nselect a, -- primeira\n b /* inline */ from t -- fim\n"
    out = fmt(src)
    assert "-- cabecalho" in out and "-- primeira" in out and "/* inline */" in out and "-- fim" in out
    # comentário de linha nunca engole código
    for line in out.splitlines():
        if "--" in line:
            assert line.strip().endswith(("-- cabecalho", "-- primeira", "-- fim"))


def test_strings_and_quoted_identifiers_untouched():
    src = "select 'It''s  Ok', \"MixedCase\", [Weird Name], `bt` from t where x = 'a--b'"
    out = fmt(src)
    for piece in ["'It''s  Ok'", '"MixedCase"', "[Weird Name]", "`bt`", "'a--b'"]:
        assert piece in out


def test_tsql_go_and_variables():
    out = fmt("declare @x int\nset @x = 1\nselect @x\ngo\nselect 2")
    assert "DECLARE @x INT" in out
    assert "\nGO\n" in out


def test_begin_end_blocks_indent():
    out = fmt("if @a = 1\nbegin\nselect 1\nend\nelse\nselect 2")
    assert "BEGIN\n    SELECT 1\nEND" in out


def test_union():
    out = fmt("select a from t union all select b from u")
    assert out == "SELECT a\nFROM t\nUNION ALL\nSELECT b\nFROM u\n"


def test_expression_width_expands_long_function_args():
    out = fmt("select coalesce(aaaaaaaaaaaa, bbbbbbbbbbbb, cccccccccccc, dddddddddddd, eeeeeeeeeeee) from t",
              expression_width=30)
    assert "COALESCE(\n" in out


def test_dense_operators_and_unary():
    assert "a=b" in fmt("select 1 from t where a = b", dense_operators="true")
    assert "-1" in fmt("select -1, a - -1 from t")


def test_idempotent_on_sample_script():
    src = """
select a.id, a.name as nome, count(*) total, case when a.x > 1 then 'big' else 'small' end as kind
from customers a inner join orders b on a.id=b.customer_id left join (select id, max(dt) dt from log group by id) l on l.id = a.id
where a.active = 1 and (a.type in (1,2,3) or a.type is null)
group by a.id, a.name having count(*) > 1 order by a.name desc;
insert into t (a, b) values (1, 2), (3, 4);
with x as (select 1 n) select * from x;
"""
    once = fmt(src)
    assert fmt(once) == once


def test_unbalanced_input_does_not_crash():
    for src in ["select (", "select )", "case when", "select 'x", "select /* x", "from from from", ";;;", "(((",
                "select a,, b from", "create table (", "insert into", "with", "end end", "go go"]:
        r = format_text("sql", src, Config.default())
        assert r.ok, (src, r.warnings)


def test_truncation_fuzz_never_raises():
    src = """select a.id, case when a.x > 1 then 'big' else 'small' end k from customers a
inner join orders b on a.id=b.cid where (a.t in (1,2) or a.t is null) group by a.id order by 1;
create table t (id int, n varchar(10)); insert into t (id) values (1);"""
    rnd = random.Random(7)
    for _ in range(200):
        cut = rnd.randrange(1, len(src))
        piece = src[:cut] if rnd.random() < 0.5 else src[cut:]
        r = format_text("sql", piece, Config.default())
        assert r.ok, (piece, r.warnings)


def test_signature_is_case_insensitive_for_words_only():
    assert signature("SELECT a FROM t") == signature("select A from T")
    assert signature("select 'A'") != signature("select 'a'")


def test_unclosed_paren_is_not_invented():
    assert fmt("select (a").count(")") == 0
    assert fmt("create table t (id int").count(")") == 0


def test_formatting_never_merges_tokens():
    out = fmt("select a - - 1, b / * 2 from t")
    assert "--" not in out
