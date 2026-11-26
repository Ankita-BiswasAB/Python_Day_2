# A raw string keeps LaTeX commands intact until Jinja renders the report values.
REPORT_TEMPLATE = r"""
% Page setup and the packages used for the wide, multi-page report table.
\documentclass[10pt]{article}
\usepackage[a4paper,landscape,margin=0.5in]{geometry}
\usepackage{longtable}
\usepackage{color}
\usepackage{colortbl}
\usepackage{array}
\definecolor{ReportBlue}{rgb}{0.20,0.35,0.42}
\definecolor{TotalBlue}{rgb}{0.87,0.93,0.97}
% Load the supplied font files directly, avoiding an extra TeX font package.
\font\reportfont="[pdf_fonts/trebuc.ttf]" at 8.5pt
\font\reportbold="[pdf_fonts/trebucbd.ttf]" at 8.5pt
\font\reportitalic="[pdf_fonts/trebucit.ttf]" at 7.5pt
\font\reportbolditalic="[pdf_fonts/trebucbi.ttf]" at 7.5pt
\font\reporttitle="[pdf_fonts/trebucbd.ttf]" at 15pt
\font\reportnamebold="[pdf_fonts/trebucbd.ttf]" at 10pt
\renewcommand{\textbf}[1]{\begingroup\reportbold #1\endgroup}
{% raw %}
% Fixed-width right-aligned metric columns keep headings aligned with values.
\newcolumntype{R}{>{\raggedleft\arraybackslash}p{0.85in}}
\newcommand{\columnheader}[1]{\multicolumn{1}{>{\raggedleft\arraybackslash}p{0.85in}}{\textcolor{ReportBlue}{\textbf{#1}}}}
\newlength{\investornamewidth}
\newcommand{\investortitle}[1]{%
  \settowidth{\investornamewidth}{{\reportnamebold #1}}%
  \textcolor{ReportBlue}{\underline{\raisebox{1.5pt}{\makebox[\investornamewidth][l]{{\reportnamebold #1}}}}}%
}
\newdimen\investoravailable
\newdimen\investorneeded
\newcommand{\ensureinvestorroom}[1]{%
  \par
  \investoravailable=\pagegoal
  \advance\investoravailable by -\pagetotal
  \investorneeded=100pt
  \dimen0=#1\baselineskip
  \multiply\dimen0 by 7
  \divide\dimen0 by 5
  \advance\investorneeded by \dimen0
  \ifdim\investoravailable<\investorneeded \newpage\fi
}
\newcommand{\reportdivider}{%
  \par\noindent
  \hbox to \textwidth{%
    \leaders\hbox to 8pt{\rule{5pt}{0.5pt}\hfil}\hfill
  }%
  \par
}
{% endraw %}
\setlength{\tabcolsep}{3.5pt}
\setlength{\parindent}{0pt}
\setlength{\extrarowheight}{1pt}
\renewcommand{\arraystretch}{1.1}

\begin{document}
\reportfont

% The consultant name and report type form the page heading.
\noindent{\textcolor{ReportBlue}{\reporttitle {{ consultant_name|trim|escape_latex }} Performance Summary}}\par
\vspace{-4pt}
\noindent\rule{\textwidth}{0.4pt}\par
\vspace{0.2in}

% Each investor gets a separate table, subtotal, and repeated table heading.
{% for section in report_sections %}
\ensureinvestorroom{ {{ section.row_count }} }
\noindent\investortitle{ {{- section.investor_group|trim|escape_latex -}} }\\[6pt]
{\reportfont (as of {{ reporting_date|escape_latex }})}
\vspace{0.1in}

\begin{longtable}{p{2in}*{9}{R}}
& \columnheader{Committed} &
\columnheader{Unfunded} &
\columnheader{Invested} &
\columnheader{Realized} &
\columnheader{Unrealized} &
\columnheader{Total Value} &
\columnheader{Net IRR (\%)} &
\columnheader{Net DPI (x)} &
\columnheader{Net TVPI (x)}\\[4pt]
\hline
\endfirsthead
% Repeat the current investor's column headings on continuation pages.
& \columnheader{Committed} &
\columnheader{Unfunded} &
\columnheader{Invested} &
\columnheader{Realized} &
\columnheader{Unrealized} &
\columnheader{Total Value} &
\columnheader{Net IRR (\%)} &
\columnheader{Net DPI (x)} &
\columnheader{Net TVPI (x)}\\[4pt]
\hline
\endhead
% Render only the selected investor's entities in this section.
{% for row in section.report_rows %}
{{ row.entity_name|escape_latex }} &
{{ row.committed|escape_latex }} &
{{ row.unfunded|escape_latex }} &
{{ row.invested|escape_latex }} &
{{ row.realized|escape_latex }} &
{{ row.unrealized|escape_latex }} &
{{ row.total_value|escape_latex }} &
{{ row.net_irr|escape_latex }} &
{{ row.net_dpi|escape_latex }} &
{{ row.net_tvpi|escape_latex }}\\
{% endfor %}
\hline
% Use a light-blue fill to distinguish this investor's total row.
\rowcolor{TotalBlue}
\textbf{Total} &
\textbf{ {{ section.total_row.committed|escape_latex }} } &
\textbf{ {{ section.total_row.unfunded|escape_latex }} } &
\textbf{ {{ section.total_row.invested|escape_latex }} } &
\textbf{ {{ section.total_row.realized|escape_latex }} } &
\textbf{ {{ section.total_row.unrealized|escape_latex }} } &
\textbf{ {{ section.total_row.total_value|escape_latex }} } &
\textbf{ {{ section.total_row.net_irr|escape_latex }} } &
\textbf{ {{ section.total_row.net_dpi|escape_latex }} } &
\textbf{ {{ section.total_row.net_tvpi|escape_latex }} }\\
\end{longtable}
{% if section.has_divider %}
\vspace*{0.3in}
\reportdivider
\vspace*{0.3in}
{% elif section.has_next %}
\vspace{0.5in}
{% endif %}
{% endfor %}

\vspace{1.5in plus 1fil minus 1.25in}
\noindent\begin{minipage}{\textwidth}
{\reportbolditalic Notes:}\par
\vspace{0.2in}
{\reportbolditalic ****PARTNERSHIP INFORMATION – SUBJECT TO THE TERMS OF THE LIMITED PARTNERSHIP AGREEMENT OF THE APPLICABLE DAWSON FUND****}\par
\vspace{0.25in}
{\reportitalic
\baselineskip=8pt
\begin{list}{$\bullet$}{\setlength{\leftmargin}{0.12in}
\setlength{\labelwidth}{0.08in}
\setlength{\labelsep}{0.04in}
\setlength{\itemsep}{0pt}
\setlength{\topsep}{0pt}
\setlength{\parsep}{0pt}}
\item These are preliminary estimates and are subject to change. Please refer to your latest Capital Account Statement, available on the Investor Portal, as the official reference for your investment performance. Past performance is not indicative of future results. There can be no assurance that historical trends will continue during the life of any fund.
\item All amounts shown reflect the deduction of management fees, GP share/priority profit shares, partnership expenses, carried interest, taxes, borrowing costs, transaction costs and other expenses borne by the Limited Partner. In addition, Invested, Realized, Total Value, Net IRR (\%), Net DPI (x) and Net TVPI (x) amounts shown reflect any applicable subsequent closer interest and/or carrying costs.
\item Invested and Realized Capital has been adjusted to reflect return of excess capital.
\end{list}
}
\end{minipage}
\end{document}
"""