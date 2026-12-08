# IEEE Access manuscript source

The manuscript source has three entry points. `main.tex` gives the comprehensive manuscript, `submission.tex` gives the editorial candidate, and `supplementary.tex` gives the supplementary document. Editable analysis sections, the IEEEtran bibliography database, and figures and tables are versioned alongside the entry points. Final authorship, correspondence and institutional declarations require verification.

Use the unmodified official [IEEE Access template archive](https://ieeeaccess.ieee.org/wp-content/uploads/2026/05/ACCESS_latex_template_20260513-1-1.zip). Its verified SHA256 is `60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67`. The original archive is supplied separately. The builder checks this digest and copies the required official class, style, fonts, maps and assets into an isolated build directory. It preserves the template's typography and geometry.

```text
python build_manuscript.py path/to/IEEE_ACCESS_OFFICIAL_TEMPLATE.zip path/to/new-output-directory
```

The builder requires pdfLaTeX, BibTeX, and the packages declared in the class and main document. Install missing distribution packages through the distribution's package manager. It keeps intermediate logs under the build directory. To regenerate numerical tables and publication figures, run `python generate_tables.py <final-observatory> <previous-aggregate-companion> <this-directory>`. The data, code and article have distinct provenance. All external and clinical claims are limited to the admitted evidence.

## Editorial reading order

The three manuscript entry points use the official IEEE Access class and caption
numbering. Prose is composed in two columns with multicol. Wide figures and
tables stay in the page stream between their introduction and interpretation.
Historical supplemental table series use longtable to continue across pages
without manual breaks. The verified template archive and build command above
apply to all three editions.
