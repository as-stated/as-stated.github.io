import Mathlib.Analysis.Calculus.ContDiff.Operations
import Mathlib.Topology.Order.IntermediateValue
import Mathlib.Topology.MetricSpace.Pseudo.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity

/-!
Run 14 S1. The first real-valued witness for (4.2), (4.3) and Theorem 4.2
in El-Morshedy and Ruiz-Herrera, Journal of Mathematical Biology 90:40.

The square of the Euclidean radius of (J,A) is J²+A².
-/

open Filter Set Topology

noncomputable section

namespace DelayedPopulationTwoCycle

abbrev State := ℝ × ℝ

def a : ℝ := 40
def k : ℝ := 1 / 2
def gamma : ℝ := 1 / 2
def eta : ℝ := 1
def mu : ℝ := 1 / 10

def recruitment (x : ℝ) : ℝ := 119 * x / (80 * (11 + 3 * x))
def perCapita (x : ℝ) : ℝ := 119 / (80 * (11 + 3 * x))

def step (p : State) : State :=
  ((a * k * p.2 + gamma * k * p.1) / (1 + eta * p.1),
    recruitment p.1 + mu * p.2)

def orbit (p : State) : ℕ → State
  | 0 => p
  | n + 1 => step (orbit p n)

def nonnegative (p : State) : Prop := 0 ≤ p.1 ∧ 0 ≤ p.2
def positive (p : State) : Prop := 0 < p.1 ∧ 0 < p.2
def sqRadius (p : State) : ℝ := p.1 ^ 2 + p.2 ^ 2
def weight (p : State) : ℝ := p.1 + 20 * p.2

def localEscape : Prop :=
  ∃ r : ℝ, 0 < r ∧ ∀ p : State,
    nonnegative p → p ≠ (0, 0) → sqRadius p < r ^ 2 →
      ∃ m : ℕ, r ^ 2 < sqRadius (orbit p m)

def first : State := (1, 3 / 16)
def second : State := (2, 1 / 8)

private theorem recruitmentNonnegative {x : ℝ} (hx : 0 ≤ x) : 0 ≤ recruitment x := by
  unfold recruitment
  positivity

private theorem recruitmentProperties :
    ContDiffOn ℝ 1 recruitment (Ici 0) ∧
      StrictMonoOn recruitment (Ici 0) ∧
      (∀ x ∈ Ici (0 : ℝ), 0 ≤ recruitment x ∧ recruitment x ≤ 119 / 240) ∧
      (∀ x ∈ Ici (0 : ℝ), recruitment x = x * perCapita x ∧ 0 < perCapita x) ∧
      StrictAntiOn perCapita (Ici 0) := by
  constructor
  · unfold recruitment
    apply ContDiffOn.div
    · exact contDiffOn_const.mul contDiffOn_id
    · exact contDiffOn_const.mul (contDiffOn_const.add (contDiffOn_const.mul contDiffOn_id))
    · intro x hx
      have hx' : 0 ≤ x := hx
      positivity
  constructor
  · intro x hx y hy hxy
    have hx' : 0 ≤ x := hx
    have hy' : 0 ≤ y := hy
    unfold recruitment
    apply (div_lt_div_iff₀ (by positivity) (by positivity)).2
    nlinarith
  constructor
  · intro x hx
    have hx' : 0 ≤ x := hx
    refine ⟨recruitmentNonnegative hx', ?_⟩
    unfold recruitment
    apply (div_le_iff₀ (by positivity)).2
    nlinarith
  constructor
  · intro x hx
    have hx' : 0 ≤ x := hx
    constructor
    · unfold recruitment perCapita
      ring
    · unfold perCapita
      positivity
  · intro x hx y hy hxy
    have hx' : 0 ≤ x := hx
    have hy' : 0 ≤ y := hy
    unfold perCapita
    apply (div_lt_div_iff₀ (by positivity) (by positivity)).2
    nlinarith

private theorem stepNonnegative {p : State} (hp : nonnegative p) :
    nonnegative (step p) := by
  obtain ⟨hJ, hA⟩ := hp
  unfold nonnegative step
  dsimp
  norm_num [a, k, gamma, eta, mu]
  have hrec := recruitmentNonnegative hJ
  exact ⟨by positivity, by positivity⟩

private theorem orbitNonnegative {p : State} (hp : nonnegative p) (n : ℕ) :
    nonnegative (orbit p n) := by
  induction n with
  | zero => exact hp
  | succ n ih => exact stepNonnegative ih

private theorem weightGrowth {p : State} (hp : nonnegative p) (hsmall : p.1 ≤ 1/10) :
    (111/110 : ℝ) * weight p ≤ weight (step p) := by
  obtain ⟨hJ, hA⟩ := hp
  have hjcalc : (10/11 : ℝ) * (20 * p.2 + (1/4 : ℝ) * p.1) ≤
      (20 * p.2 + (1/4 : ℝ) * p.1) / (1 + p.1) := by
    apply (le_div_iff₀ (by positivity)).2
    have hprod := mul_nonneg (show 0 ≤ 20*p.2 + (1/4 : ℝ) * p.1 by positivity)
      (show 0 ≤ (1/10 : ℝ) - p.1 by linarith)
    nlinarith
  have hrec : (119/904 : ℝ) * p.1 ≤ recruitment p.1 := by
    unfold recruitment
    apply (le_div_iff₀ (by positivity)).2
    nlinarith [mul_nonneg hJ (show 0 ≤ (1/10 : ℝ) - p.1 by linarith)]
  unfold weight step
  dsimp
  norm_num [a, k, gamma, eta, mu]
  linarith

private theorem coordinateBounds {p : State} (hp : nonnegative p)
    (hr : sqRadius p ≤ (1/10 : ℝ)^2) : p.1 ≤ 1/10 ∧ p.2 ≤ 1/10 := by
  obtain ⟨hJ, hA⟩ := hp
  unfold sqRadius at hr
  constructor
  · by_contra! h
    nlinarith [sq_nonneg p.2, mul_pos (show 0 < p.1 - 1/10 by linarith)
      (show 0 < p.1 + 1/10 by linarith)]
  · by_contra! h
    nlinarith [sq_nonneg p.1, mul_pos (show 0 < p.2 - 1/10 by linarith)
      (show 0 < p.2 + 1/10 by linarith)]

private theorem escapeProof : localEscape := by
  refine ⟨1/10, by norm_num, ?_⟩
  intro p hp hne _
  by_contra! hStay
  have hw0 : 0 < weight p := by
    obtain ⟨hJ, hA⟩ := hp
    unfold weight
    by_contra! h
    apply hne
    exact Prod.ext (by dsimp; linarith) (by dsimp; linarith)
  have hgrowth (n : ℕ) : weight p + (n : ℝ) * (weight p/110) ≤ weight (orbit p n) := by
    induction n with
    | zero => simp [orbit]
    | succ n ih =>
      have hn0 : 0 ≤ (n : ℝ) := by positivity
      have hsmall := (coordinateBounds (orbitNonnegative hp n) (hStay n)).1
      have hstep := weightGrowth (orbitNonnegative hp n) hsmall
      change 111/110 * weight (orbit p n) ≤ weight (orbit p (n + 1)) at hstep
      rw [Nat.cast_succ]
      nlinarith [mul_nonneg hn0 (le_of_lt hw0)]
  obtain ⟨n, hn⟩ := exists_nat_gt ((21/10 : ℝ) / (weight p/110))
  have hunbounded : (21/10 : ℝ) < (n : ℝ) * (weight p/110) :=
    (div_lt_iff₀ (by linarith)).1 hn
  obtain ⟨hj, ha⟩ := coordinateBounds (orbitNonnegative hp n) (hStay n)
  have hupper : weight (orbit p n) ≤ 21/10 := by
    unfold weight
    linarith
  linarith [hgrowth n]


private theorem stepPositive {p : State} (hp : positive p) : positive (step p) := by
  obtain ⟨hJ, hA⟩ := hp
  unfold positive step
  dsimp
  norm_num [a, k, gamma, eta, mu]
  have hrec := recruitmentNonnegative (le_of_lt hJ)
  exact ⟨by positivity, by positivity⟩

private theorem orbitPositive {p : State} (hp : positive p) (n : ℕ) :
    positive (orbit p n) := by
  induction n with
  | zero => exact hp
  | succ n ih => exact stepPositive ih

private theorem firstStep : step first = second := by
  norm_num [step, first, second, a, k, gamma, eta, mu, recruitment]

private theorem secondStep : step second = first := by
  norm_num [step, first, second, a, k, gamma, eta, mu, recruitment]

private theorem twoPhases (n : ℕ) :
    orbit first (2*n) = first ∧ orbit first (2*n+1) = second := by
  induction n with
  | zero => exact ⟨rfl, firstStep⟩
  | succ n ih =>
    have hn1 : 2*(n+1) = (2*n+1)+1 := by omega
    rw [hn1]
    change step (orbit first (2*n+1)) = first ∧
      step (step (orbit first (2*n+1))) = second
    rw [ih.2, secondStep, firstStep]
    exact ⟨rfl, rfl⟩

private theorem noLimit : ∀ q : State, ¬ Tendsto (orbit first) atTop (𝓝 q) := by
  intro q hlim
  have hfst : Tendsto (fun n => (orbit first n).1) atTop (𝓝 q.1) :=
    (continuous_fst.tendsto q).comp hlim
  obtain ⟨N, hN⟩ := Metric.tendsto_atTop.1 hfst (1/4) (by norm_num)
  have he := hN (2*N) (by omega)
  have ho := hN (2*N+1) (by omega)
  rw [(twoPhases N).1, Real.dist_eq] at he
  rw [(twoPhases N).2, Real.dist_eq] at ho
  unfold first at he
  unfold second at ho
  have h₁ := (abs_lt.1 he).1
  have h₂ := (abs_lt.1 ho).2
  dsimp at h₁ h₂
  linarith

private theorem positiveEquilibrium : ∃ p : State, positive p ∧ step p = p := by
  let F : ℝ → ℝ := fun x => 108*x^2 + 477*x - 893
  have hF : Continuous F := by
    dsimp [F]
    fun_prop
  have hmem : (0 : ℝ) ∈ Icc (F 1) (F 2) := by norm_num [F]
  obtain ⟨J, hJ, hzero⟩ := intermediate_value_Icc (a := (1 : ℝ)) (b := 2)
    (by norm_num) hF.continuousOn hmem
  change 108 * J ^ 2 + 477 * J - 893 = 0 at hzero
  have hj : 0 < J := lt_of_lt_of_le (by norm_num) hJ.1
  let A : ℝ := J * (J+3/4) / 20
  have ha : 0 < A := by dsimp [A]; positivity
  refine ⟨(J,A), ⟨hj,ha⟩, ?_⟩
  apply Prod.ext
  · change (a*k*A+gamma*k*J) / (1+eta*J) = J
    norm_num [a, k, gamma, eta]
    apply (div_eq_iff (ne_of_gt (by positivity))).2
    dsimp [A]
    ring
  · change recruitment J + mu*A = A
    have hf : recruitment J = (9/10 : ℝ)*A := by
      unfold recruitment
      apply (div_eq_iff (ne_of_gt (by positivity))).2
      dsimp [A]
      nlinarith [congrArg (fun t : ℝ => J*t) hzero]
    rw [hf]
    norm_num [mu]
    ring

theorem sourceWitness :
    0 < a ∧ 0 < eta ∧ k ∈ Ioo (0 : ℝ) 1 ∧ mu ∈ Ioo (0 : ℝ) 1 ∧
      gamma ∈ Icc (0 : ℝ) 1 ∧
    ContDiffOn ℝ 1 recruitment (Ici 0) ∧
      StrictMonoOn recruitment (Ici 0) ∧
      (∀ x ∈ Ici (0 : ℝ), 0 ≤ recruitment x ∧ recruitment x ≤ 119 / 240) ∧
      (∀ x ∈ Ici (0 : ℝ), recruitment x = x * perCapita x ∧ 0 < perCapita x) ∧
      StrictAntiOn perCapita (Ici 0) ∧
      (∀ p, nonnegative p → nonnegative (step p)) ∧
      step (0,0) = (0,0) ∧ localEscape ∧
    (∃ p : State, positive p ∧ step p = p) ∧
    positive first ∧ positive second ∧ first ≠ second ∧
    step first = second ∧ step second = first ∧
    (∀ n, positive (orbit first n)) ∧
    (∀ q : State, ¬ Tendsto (orbit first) atTop (𝓝 q)) := by
  obtain ⟨hc, hm, hb, hf, hg⟩ := recruitmentProperties
  exact ⟨by norm_num [a], by norm_num [eta], by norm_num [k, mem_Ioo],
    by norm_num [mu, mem_Ioo], by norm_num [gamma, mem_Icc],
    hc, hm, hb, hf, hg, fun _ h => stepNonnegative h,
    by norm_num [step, recruitment], escapeProof,
    positiveEquilibrium, by norm_num [positive, first], by norm_num [positive, second],
    fun h => by have hh := congrArg Prod.fst h; norm_num [first, second] at hh,
    firstStep, secondStep, orbitPositive (by norm_num [positive, first]), noLimit⟩

end DelayedPopulationTwoCycle

end

#print axioms DelayedPopulationTwoCycle.sourceWitness

