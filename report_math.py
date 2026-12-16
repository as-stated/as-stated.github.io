"""Render exact, source-bound legacy report equations without altering released bytes.

The allowlist identifies report fragments produced from the retained, checked
LaTeX. The older hand-transcribed image alts are not treated as TeX. Keep the
ordinary case renderer strict; unsupported conversion fails rather than silently
dropping mathematical content.
"""
import hashlib
import html
import re

import mathml

# Frozen full-text hashes: the published image/TeX pairs were created together
# from the reviewed editable sources. A changed fragment requires a new review.
REVIEWED = {
    "26fc5561946b30b8bd38517d7727e02dde957dd2c6321a4868699230c51fb232": "acga-optimality-certificate",
    "56df6520ed235ea4e01078244ef8c8c586ef12eca994735a3b4dbde0a650f71b": "breaking-barriers",
    "53598bddd09b9dd3085da24ba15ad6fdb380f6e439964e74379d6cb2774893c1": "decision-space-decomposition",
    "6306f3cf5c5bd465661687cd94c24d00e1ebee7af24afe3f7a24b7b9600b5dff": "degenerate-transportation-pivot",
    "593bec76bb2eeec40b9d41ba40957677d5e82c3e1acd78783d67db6d21936edd": "discrete-sis-disease-free-stability",
    "01bd80efa0f0fbd663110523a44d85524a029c5e7c8d820f34c422f51c01445d": "eco-epidemiological-e2-stability",
    "87fe8a6690ab4b6ec36c8433eddd53b4a98ba5dc152a08f6b49a92c8267455ce": "generalized-prouhet-identities",
    "6086557f13a28120c534fda4d7ad78f82d2ee656774574733d95484e39cb4cf2": "h5n1-endemic-global-stability",
    "d89a12fbe39b41a5dccf036c31fdfeabd01298e7de1ea727085abd49c7108245": "inactive-constraint-normal-cone",
    "0705b38efb8c95fd4015b7befa56a9b905d31593b6a8e8a29629efc252f84fb1": "large-games-strategic-complementarities",
    "488d899c8ba15a973f4ddca7f73ec2121237e5a6d47389eb2e0a69ab14242603": "nonbossy-mechanisms",
    "7d37aa3298806f20531d519e9ee61d6518afa3d3fff401249e211c70b31b8924": "online-conformal-tie-selection",
    "e533c5b565ba2e4d44eaed436c29c4351a0e702d334837f3d7e031fe08b2a6bc": "peer-prediction-learning-agents",
    "f5e43203089e894930ee316d5ea96404aadfdb4886f3c2377560480b9967b983": "proportional-division-value",
    "bf6b7ba20ded2f3b29807c18c48101575acea8692d76ce31556e167973599e14": "rapid-gradient-null-update",
    "872e16564323c2060faa89ec221fbed4d2090d91b21b605a2fae48e95e49efe3": "safe-implementation",
    "03ec8adad1f2bdbac332ea91f17b92342079736b5996e3842b31a6586784d67a": "symbiotic-pnt",
    "91f58ebfc196be20ba61097e9f5e777294a2fbcee6be184a8a8ff3290cfad574": "tecp-candidate-pooling",
    "fa01ee1876760006688bdf8624958f1871e92cd933ad9e78c1804a2b0dc5e74e": "theta-parametric-topology-sequences",
}

# Defined verbatim in the corresponding editable report preambles.
MACROS = {
    "nonbossy-mechanisms": {"R": r"\mathbb{R}", "IR": r"\mathrm{IR}"},
    "peer-prediction-learning-agents": {"opt": r"\operatorname{opt}"},
    "proportional-division-value": {"Gnz": r"\mathcal G^N_{\mathrm{nz}}", "PD": r"\mathrm{PD}"},
    "safe-implementation": {"Nat": r"\mathbb{N}"},
}

IMAGE = re.compile(
    r'<(?P<tag>span|div) class="(?P<cls>report-math-inline|math-display)">'
    r"""<img alt=(?P<quote>['"])(?P<tex>.*?)(?P=quote) src="data:image/png;base64,[A-Za-z0-9+/=]+">"""
    r'</(?P=tag)>'
)

def normalize(tex, report):
    """Expand verified local macros and equivalent supported TeX notation."""
    macros = MACROS.get(report, {})
    tex = re.sub(r"\\([A-Za-z]+)(?![A-Za-z])", lambda m: macros.get(m[1], m[0]), tex)
    tex = re.sub(r"\\[td]frac(?![A-Za-z])", lambda _: r"\frac", tex)
    tex = re.sub(r"\\displaystyle\b\s*", "", tex)
    tex = re.sub(r"\\boxed(?=\{)", "", tex)
    tex = tex.replace("*_{", r"\ast_{")
    # A tagged equation retains its explicit label as mathematical text.
    tex = re.sub(r"\\tag\{([0-9]+[a-z]?)\}", lambda m: r"\qquad\text{(" + m[1] + ")}", tex)
    tex = re.sub(r"\\(?:begin|end)\{equation\*?\}", "", tex)
    # latex2mathml supports arrays, but not align/aligned. Keep each row and
    # alignment cell as-is; no formula is combined or discarded.
    def align(m):
        body = m[2].strip()
        rows = body.split(r"\\")
        counts = [len(row.split("&")) for row in rows]
        if len(set(counts)) != 1:
            raise mathml.MathError(f"{report}: inconsistent alignment columns")
        cols = ("rl" * ((counts[0] + 1) // 2))[:counts[0]]
        return r"\begin{array}{" + cols + "}" + body + r"\end{array}"
    tex = re.sub(r"\\begin\{(align\*?|aligned)\}(.*?)\\end\{\1\}", align, tex, flags=re.S)
    return tex.strip()

def render(fragment):
    digest = hashlib.sha256(fragment.encode("utf-8")).hexdigest()
    report = REVIEWED.get(digest)
    if digest in TRANSCRIPTIONS:
        sources = TRANSCRIPTIONS[digest]
        formulas = iter(sources)
        def replace_old(match):
            tex = next(formulas)
            display = bool(match["display"])
            return mathml._formula(normalize(tex, ""), display, "source-matched legacy formula", reviewed_report=True)
        result, count = OLD_IMAGE.subn(replace_old, fragment)
        if count != len(sources) or "<img" in result:
            raise mathml.MathError("incomplete source-matched legacy equation conversion")
        return result
    if report is None:
        if re.search(r"<img\b", fragment, re.I):
            raise mathml.MathError("unreviewed report equation image; use editable LaTeX and MathML")
        return render_new_tex(render_plain(fragment, digest))

    def equation(match):
        tex = html.unescape(match["tex"])
        display = match["cls"] == "math-display"
        body = mathml._formula(normalize(tex, report), display, report, reviewed_report=True)
        if display:
            return '<div class="math-display">' + body + '</div>'
        return '<span class="report-math-inline">' + body + '</span>'

    result, n = IMAGE.subn(equation, fragment)
    if n != fragment.count("<img") or "<img" in result:
        raise mathml.MathError(f"{report}: unconverted equation image")
    return result
# Each ordered tuple was matched to the corresponding exact published PDF's
# same-byte editable source. The source fragment hash freezes the image order.
TRANSCRIPTIONS = {
    "5acc6bf3044a131fd5fe5110be5608beb997306f3c985629392f275f3643f6cb": (
        r"r(a_1,a_2)=\mathbf 1\{a_1=a_2\}.",
        r"p_i(0)=\frac35,\qquad p_i(1)=\frac25.",
        r"q(0,0)=\frac35,\qquad q(1,1)=\frac25,",
        r"V(p_1\otimes p_2)=\left(\frac35\right)^2+\left(\frac25\right)^2=\frac{13}{25}.",
        r"\Pr(a_2=0)=\frac35=\frac{15}{25}.",
    ),
    "ed67f559556fcc5d873827188b9cdd0133a64c89aef6bfacf1c772120cce523a": (
        r"x=(1,-1,0,1,-6,-5,-3,-5),\qquad Y(0)=Y(1)=(-1,2,2,0,5,1,-5,3),",
        r"z=(1,0,1,1,0,0,1,0),\qquad \theta_0=0.",
        r"\binom{8}{4}",
        r"\min_{q\in\mathcal Z}(2q-\mathbf1)'r_q=\frac{12}{23}>0,\qquad \max_{q\in\mathcal Z}(2q-\mathbf1)'r_q=4.",
        r"p(0)=2\min\{69/70,2/70\}=2/35>0.05.",
        r"C_{printed}=\left[-\frac{2869}{340},-\frac{1305}{731}\right]\approx[-8.4382,-1.7852],",
        r"\mathcal C_{exact}=(-\infty,-811/51]\;\cup\;[-4773/493,\infty).",
        r"(2q-\mathbf1)'r_q=2r_q'r_q>0,",
        r"a_{q,z}=\frac{(q-z)'r_q}{r_q'r_q},",
    ),
    "dd0cb7ce50df02ff4b865ca558f65986457b16d3895761b2a13faa044f6cc8e9": (
        r"u_2=(1,1),\quad u_3=(1,-1),\quad u_4=(-1,1),\quad u_5=(-1,-1).",
        r"w(a)=\left(a,\tfrac12-a,\tfrac12-a,a\right),\qquad 0\leq a\leq\tfrac12.",
        r"q_A=(1/4,1/4,1/4,1/4),\qquad q_B=(2/5,1/10,1/10,2/5).",
        r"d=(1,-1,-1,1)'.",
        r"d'q_A=0,\qquad d'q_B=\frac35.",
        r"\mathcal W_0=\{w\in\Delta:X_0w=x_{10}\}",
        r"d_t'(w-w')=0\quad\text{for all }w,w'\in\mathcal W_0.",
    ),
    "eb1cc29767ed4dba0cdd2b94b9fd9106e90e49dd2c1279aa9b930d7ba00c6597": (
        r"x^1=(A,C)",
        r"\begin{aligned}x^1&=(A,C),\\x^2&=\left(A,\tfrac14 C+\tfrac34 D\right),\\x^3&=\left(\tfrac12 A+\tfrac12 B,\tfrac12 C+\tfrac12 D\right).\end{aligned}",
        r"x^1\to x^2\to\cdots\to x^{T}",
    ),
    "e12006daef1ed4d9eecd5f0bfca1d49004fd361d62268640f8287cbf634afa22": (
        r"\widehat\mu_{zd}(m)=\sqrt n",
        r"q\sqrt n\{1-2\,\mathbf{1}_{\{Z=0\}}\}+O(1).",
        r"\frac1n\sum_{i=1}^n q\sqrt n\{1-2\,\mathbf{1}_{\{Z_i=0\}}\}\ \Rightarrow\ N(0,q^2).",
        r"n_v^{-1}\operatorname{Var}\left\{\widehat\psi(O)-\theta\widehat\delta(O)\mid\text{training data}\right\}\overset{p}{\to}0,",
    ),
    "e7b64939b92944cb2a6d2a4eacabec70cc1a868177a470f94e8b38b35456e16e": (
        r"h(0)=h(4)=\frac{15}{328},\qquad h(1)=h(3)=1.",
        r"\lambda_0=-\log 3,\qquad \lambda_1=\log 3,\qquad \theta_0=\lambda_1-\lambda_0=\log 9.",
        r"\Pr_{\lambda_1}(Y=3)=\frac45,\qquad \Pr_{\lambda_0}(Y=1)=\frac45.",
        r"\left(\frac45\right)^8=0.16777216.",
        r"\binom{8}{4}",
        r"p=\frac{2}{70}=\frac{1}{35}<0.05",
        r"1-0.16777216=0.83222784.",
    ),
    "4500d01e1fa645e667be99e54ae3ca8085c624cf760a4de37ac83f30effcc7d7": (
        r"U_i(a_i\mid t_i)=\int u_i\bigl(a_i,s_{-i}(t_{-i});t_i,t_{-i}\bigr)\,dP(t_{-i}\mid t_i).",
        r"w_i(t_i)=(t_i,1-t_i).",
        r"s_i(t_i)=\begin{cases}L,&t_i\geq \tfrac12,\\R,&t_i<\tfrac12.\end{cases}",
        r"U_i(L\mid t_i)=\frac{t_i}{2},\qquad U_i(R\mid t_i)=\frac{1-t_i}{2}.",
    ),
}
OLD_IMAGE = re.compile(r"""<img alt='[^']*'(?P<display> class='math-display')? src="data:image/png;base64,[A-Za-z0-9+/=]+" />""")
# Display expressions checked against the rendered, exact released PDFs. The
# robust-optimization PDF uses u^0 and u^1, not the old HTML's u_0 and u_1.
PLAIN_DISPLAY = {
    "314feff22493e5e077b6154d7c5c70f211d7b7ebfae69a4944b576c331c3f07f": (
        r"F(x)=x^2,\qquad g_1(x,y)=y^2,\qquad g_0(x,y)=y.",
        r"Y(x,-1)=\{y:y^2\le x^2\}=[-|x|,|x|].",
        r"\inf_{y\in Y(x,-1)}g_0(x,y)=-|x|.",
        r"E=\{(x_0,x):x\in[-1,1],\ x_0\ge-|x|\}.",
        r"\lambda_0=t,\qquad \lambda_1=t/2,\qquad u^0=t,\qquad u^1=-t,\qquad \xi=-1.",
        r"\sigma(x_0,x)=-t\left(x_0+\frac{1+x^2}{2}\right).",
    ),
    "f6ff4e7f65f2f6e350c49e7330e33f94558163047785646d9eaa99352a8d6609": (
        r"(S_k,I_k,C_k,A_k)=(0,0,0,1)",
        r"S_1=\frac{0.58h}{1+0.5h-0.05\Delta B_{1,0}},\qquad\Delta B_{1,0}\sim N(0,h).",
        r"\Delta B_{1,0}>\frac{1+0.5h}{0.05}",
        r"1-\Phi\left(\frac{1+0.5h}{0.05\sqrt h}\right)>0",
        r"S_1=\frac{1+0.5h}{1+0.5h-0.05\Delta B_{1,0}},\qquad I_1=C_1=A_1=0.",
        r"S_1=\frac{0.58h}{1+0.5h},\qquad A_1=\frac{1}{1+0.58h},\qquad I_1=C_1=0.",
        r"S_1+A_1-1=\frac{0.0464h^2}{(1+0.5h)(1+0.58h)}=4.5902917308\times10^{-6}>0.",
    ),
    "3d4e5f18857e91dd8287ec57df33060b79ce5c8c8a0c9fd72d62e6ca64bf3e59": (
        r"p=T_{(\hat\kappa+1)},",
    ),
}
PLAIN_INLINE = {
    "3d4e5f18857e91dd8287ec57df33060b79ce5c8c8a0c9fd72d62e6ca64bf3e59": (
        r"T_i=g(X_i)",r"\operatorname{Unif}([0,1])",
        r"T_i,R_i\sim\operatorname{Unif}([0,1])",r"T_i=g(X_i)",
        r"F_T(T_{(\hat\kappa+1)})",
    ),
}
# Exact literal source snippets, normalized only for whitespace. All are scoped
# to the frozen report fragment; never infer math from arbitrary prose.
PLAIN_PRE = {
    "cfd85cc7399df2e602025f8965b59920202e8be605626c78908eb617ae56ec94": (
        ("L<sub>DP</sub> = |(1 \u2212 q<sub>1</sub>)\u03bc<sub>01</sub> + q<sub>1</sub>\u03bc<sub>11</sub> \u2212 {(1 \u2212 q<sub>0</sub>)\u03bc<sub>00</sub> + q<sub>0</sub>\u03bc<sub>10</sub>}|,", r"L_{\mathrm{DP}}=\left|(1-q_1)\mu_{01}+q_1\mu_{11}-\{(1-q_0)\mu_{00}+q_0\mu_{10}\}\right|,", True),
        ("L<sub>EOd</sub> = |\u03bc<sub>00</sub> \u2212 \u03bc<sub>01</sub>| + |\u03bc<sub>10</sub> \u2212 \u03bc<sub>11</sub>|.", r"L_{\mathrm{EOd}}=|\mu_{00}-\mu_{01}|+|\mu_{10}-\mu_{11}|.", True),
        ("|S<sub>00</sub> | = 3, |S<sub>01</sub> | = 1, |S<sub>10</sub> | = 1, |S<sub>11</sub> | = 3.", r"|S_{00}|=3,\quad |S_{01}|=1,\quad |S_{10}|=1,\quad |S_{11}|=3.", True),
        ("\u03bc<sub>00</sub> = \u03bc<sub>01</sub> = 0, \u03bc<sub>10</sub> = \u03bc<sub>11</sub> = 1.", r"\mu_{00}=\mu_{01}=0,\qquad\mu_{10}=\mu_{11}=1.", True),
        ("L<sub>EOd</sub> = 0, L<sub>DP</sub> = |3/4 \u2212 1/4| = 1/2.", r"L_{\mathrm{EOd}}=0,\qquad L_{\mathrm{DP}}=|3/4-1/4|=1/2.", True),
        ("L<sub>DP</sub> = 0.50, L<sub>EOd</sub> = 0.", r"L_{\mathrm{DP}}=0.50,\qquad L_{\mathrm{EOd}}=0.", True),
        ("L<sub>EOd</sub> \u2265 |\u03bc<sub>00</sub> + \u03bc<sub>10</sub> \u2212 \u03bc<sub>01</sub> \u2212 \u03bc<sub>11</sub>|.", r"L_{\mathrm{EOd}}\ge|\mu_{00}+\mu_{10}-\mu_{01}-\mu_{11}|.", True),
    ),
    "2a1db62aa301959731a0c97033659a81f74e66de85dcdd089d10022406e21faf": (
        ("g\u0303(x) = (g \u2212 nq)/(p \u2212 q).", r"\tilde g(x)=\frac{g-nq}{p-q}.", True),
        ("Var(g\u0303(x)) = [mp(1 \u2212 p) + (n \u2212 m)q(1 \u2212 q)]/(p \u2212 q)\xb2.", r"\operatorname{Var}(\tilde g(x))=\frac{mp(1-p)+(n-m)q(1-q)}{(p-q)^2}.", True),
        ("Var(g\u0303(x)) = n[4e<sup>\u03b5</sup>/(e<sup>\u03b5</sup> \u2212 1)\xb2] + nf<sub>x</sub>.", r"\operatorname{Var}(\tilde g(x))=n\frac{4e^\varepsilon}{(e^\varepsilon-1)^2}+nf_x.", True),
        ("Var(f\u0302<sub>x</sub>) = 4e<sup>\u03b5</sup>/[n(e<sup>\u03b5</sup> \u2212 1)\xb2] + f<sub>x</sub>/n.", r"\operatorname{Var}(\hat f_x)=\frac{4e^\varepsilon}{n(e^\varepsilon-1)^2}+\frac{f_x}{n}.", True),
        ("g\u0303(x) = 4Y \u2212 1 \u2208 {\u22121, 3}", r"\tilde g(x)=4Y-1\in\{-1,3\}", True),
        ("4e<sup>\u03b5</sup>/(e<sup>\u03b5</sup> \u2212 1)\xb2 = 3.", r"\frac{4e^\varepsilon}{(e^\varepsilon-1)^2}=3.", False),
        ("p \u2212 q = (e<sup>\u03b5</sup> \u2212 1)/(2(e<sup>\u03b5</sup> + 1))", r"p-q=(e^\varepsilon-1)/(2(e^\varepsilon+1))", False),
        ("q = 1/(e<sup>\u03b5</sup> + 1)", r"q=1/(e^\varepsilon+1)", False),
        ("f\u0302<sub>x</sub> = g\u0303(x)/n", r"\hat f_x=\tilde g(x)/n", False),
    ),
    "39495f15976c91ee44f43a92621f5f00c270477d0a294407764541ee4def55b8": (
        ("d(u, v) = 0 when u = v, and d(u, v) = 1 + |\u03d5(u) \u2212 \u03d5(v)| when u \u2260 v.", r"d(u,v)=\begin{cases}0,&u=v,\\1+|\phi(u)-\phi(v)|,&u\ne v.\end{cases}", True),
        ("d(Tn, Tm) = 1 + (m \u2212 n)/[(n + 1)(m + 1)] &lt; 1 + (m \u2212 n)/(nm) = d(n, m).", r"d(Tn,Tm)=1+\frac{m-n}{(n+1)(m+1)}<1+\frac{m-n}{nm}=d(n,m).", True),
        ("d(Tp, Tn) = 1 + 1/(n + 1) &lt; 1 + 1/n = d(p, n).", r"d(Tp,Tn)=1+\frac{1}{n+1}<1+\frac1n=d(p,n).", True),
        ("d(T<sup>k</sup>n, p) = 1 + 1/(n + k) \u2192 1,", r"d(T^kn,p)=1+\frac{1}{n+k}\to1,", True),
        ("d( p, q) = d( T p, Tq) &lt; d( p, q)", r"d(p,q)=d(Tp,Tq)<d(p,q)", False),
        ("X = N+ = {1, 2, . . .}", r"X=\mathbb N_+=\{1,2,\ldots\}", False),
        ("\u03d5(n) = 1/n", r"\phi(n)=1/n", False),
    ),
}

def render_plain(fragment, digest):
    if digest in PLAIN_DISPLAY:
        src = iter(PLAIN_DISPLAY[digest])
        def replace_display(match):
            return '<div class="math-display">' + mathml._formula(next(src), True, "reviewed PDF display", reviewed_report=True) + '</div>'
        fragment, n = re.subn(r'<p class="math-display">.*?</p>', replace_display, fragment, flags=re.S)
        if n != len(PLAIN_DISPLAY[digest]):
            raise mathml.MathError("incomplete reviewed PDF display conversion")
    if digest == "314feff22493e5e077b6154d7c5c70f211d7b7ebfae69a4944b576c331c3f07f":
        old = "u\u2080/\u03bb\u2080 = 1"
        if fragment.count(old) != 1:
            raise mathml.MathError("missing source-verified multiplier notation")
        fragment = fragment.replace(old, mathml._formula(r"u^0/\lambda_0=1", False, "reviewed multiplier"))
    if digest in PLAIN_INLINE:
        src = iter(PLAIN_INLINE[digest])
        fragment, n = re.subn(r'<span class="math-inline">.*?</span>',
                              lambda m: mathml._formula(next(src), False, "reviewed PDF inline"), fragment)
        if n != len(PLAIN_INLINE[digest]):
            raise mathml.MathError("incomplete reviewed PDF inline conversion")
    if digest in PLAIN_PRE:
        for old, tex, display in PLAIN_PRE[digest]:
            pattern = r"\s+".join(re.escape(piece) for piece in old.split())
            math = mathml._formula(tex, display, "reviewed PDF transcription", reviewed_report=True)
            if display:
                math = ('<span class="report-equation-scroll" tabindex="0" role="region" '
                        'aria-label="Scrollable equation"><span class="report-equation-scroll-hint">'
                        'Scroll horizontally if needed</span><span class="report-equation-scroll-inner">'
                        '<span class="math-display">' + math + '</span></span></span>')
            fragment, n = re.subn(pattern, lambda m: math, fragment)
            if n != 1:
                raise mathml.MathError(f"expected one reviewed PDF literal, found {n}: {old!r}")
    return fragment


# New full-text releases should use escaped editable TeX instead of image alts.
# The wrapper has plain text content and is validated by the same strict
# renderer used by case records. All old release fragments remain immutable.
NEW_TEX = re.compile(
    r'<(?P<tag>span|div) class="report-tex-(?P<mode>inline|display)">(?P<tex>[^<]+)</(?P=tag)>'
)

def render_new_tex(fragment):
    def convert(match):
        display = match["mode"] == "display"
        if (match["tag"] == "div") != display:
            raise mathml.MathError("report TeX display uses div; inline uses span")
        tex = html.unescape(match["tex"]).strip()
        if not tex:
            raise mathml.MathError("empty report TeX expression")
        body = mathml.render((r"\[" + tex + r"\]") if display else (r"\(" + tex + r"\)"),
                             "report full-text formula")
        if display:
            return body.replace('<span class="math-display" tabindex="0">', '<div class="math-display">', 1).removesuffix("</span>") + "</div>"
        return body

    result = NEW_TEX.sub(convert, fragment)
    if re.search(r'class=["\'][^"\']*\breport-tex-(?:inline|display)\b', result):
        raise mathml.MathError("malformed or nested report TeX wrapper")
    return result
