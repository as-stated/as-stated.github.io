import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Analysis.SpecificLimits.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Campaign.Pilot

namespace DirectedLimits

noncomputable section

open Filter Topology AsStatedLeanPilot

inductive Point where
  | a | b | z (n : ℕ)
  deriving DecidableEq

def short : Point → Point → Prop
  | .z _, .a | .z _, .b => True
  | _, _ => False

def arc (x y : Point) : ℝ :=
  if x = y then 0 else
    match x,y with
    | .z n,.a | .z n,.b => 1 / ((n : ℝ) + 1)
    | _,_ => 1

lemma arc_nonnegative (x y : Point) : 0 ≤ arc x y := by
  unfold arc
  split
  · norm_num
  · split <;> positivity

lemma arc_of_not_short {x y : Point} (h : x ≠ y) (hs : ¬ short x y) : arc x y = 1 := by
  cases x <;> cases y <;> simp_all [short,arc]

lemma arc_positive {x y : Point} (h : x ≠ y) : 0 < arc x y := by
  unfold arc
  simp only [ite_eq_right h]
  split <;> positivity

lemma arc_at_most_one (x y : Point) : arc x y ≤ 1 := by
  unfold arc
  split
  · norm_num
  · split <;> norm_num
    all_goals apply inv_le_one_of_one_le₀; linarith [Nat.cast_nonneg (α := ℝ) ‹ℕ›]

lemma triangle (x y z : Point) : arc x z ≤ arc x y + arc y z := by
  by_cases hxy : x = y
  · subst y
    simp [arc]
  by_cases hyz : y = z
  · subst z
    simp [arc]
  have mutuallyExclusive : ¬ (short x y ∧ short y z) := by
    cases x <;> cases y <;> cases z <;> simp [short]
  by_cases hs : short x y
  · rw [arc_of_not_short hyz (fun ht => mutuallyExclusive ⟨hs,ht⟩)]
    linarith [arc_at_most_one x z,arc_nonnegative x y]
  · rw [arc_of_not_short hxy hs]
    linarith [arc_at_most_one x z,arc_nonnegative y z]

def P (x y : Point) (_ : ℝ) := arc x y
def sourceConverges (s : ℕ → Point) (x : Point) :=
  ∀ ε > (0 : ℝ), ∀ p > (0 : ℝ), ∃ N : ℕ, ∀ n ≥ N, P (s n) x p < ε
def sourceCauchy (s : ℕ → Point) :=
  ∀ ε > (0 : ℝ), ∀ p > (0 : ℝ), ∃ N : ℕ, ∀ n ≥ N, ∀ m ≥ N, P (s n) (s m) p < ε

lemma admissible : GeneralizedThetaParametricMetric P (· + ·) := by
  refine ⟨add_is_BAction,fun x y _ _ => arc_nonnegative x y,?_,?_⟩
  · intro x y
    constructor
    · intro h
      by_contra hn
      have hz := h 1 zero_lt_one
      exact (ne_of_gt (arc_positive hn)) hz
    · intro h p _
      subst y
      simp [P,arc]
  · refine ⟨Real.log,0,⟨fun _ _ hx _ hxy => Real.log_le_log hx hxy,log_tail_iff⟩,le_rfl,?_⟩
    intro s p hs hp x z y h
    have hpos := h (s+p) (by positivity)
    rw [add_zero]
    exact Real.log_le_log hpos (triangle x y z)

theorem both_limits_and_not_cauchy :
    GeneralizedThetaParametricMetric P (· + ·) ∧ Point.a ≠ Point.b ∧
    sourceConverges Point.z Point.a ∧ sourceConverges Point.z Point.b ∧
    ¬ sourceCauchy Point.z := by
  have htail := Metric.tendsto_atTop.mp
    (show Tendsto (fun n : ℕ => (1 : ℝ) / ((n : ℝ)+1)) atTop (𝓝 0) from
      tendsto_one_div_add_atTop_nhds_zero_nat)
  refine ⟨admissible,by decide,?_,?_,?_⟩
  · intro ε he p _
    obtain ⟨N,hN⟩ := htail ε he
    exact ⟨N,fun n hn => by simpa [P,arc,Real.dist_eq,abs_of_nonneg (by positivity : 0 ≤ (n:ℝ)+1)] using hN n hn⟩
  · intro ε he p _
    obtain ⟨N,hN⟩ := htail ε he
    exact ⟨N,fun n hn => by simpa [P,arc,Real.dist_eq,abs_of_nonneg (by positivity : 0 ≤ (n:ℝ)+1)] using hN n hn⟩
  · intro h
    obtain ⟨N,hN⟩ := h (1/2) (by norm_num) 1 (by norm_num)
    have bad := hN N le_rfl (N+1) (by omega)
    norm_num [P,arc,show N ≠ N+1 by omega] at bad

end

end DirectedLimits

#print axioms DirectedLimits.arc_nonnegative
#print axioms DirectedLimits.arc_of_not_short
#print axioms DirectedLimits.arc_positive
#print axioms DirectedLimits.arc_at_most_one
#print axioms DirectedLimits.triangle
#print axioms DirectedLimits.admissible
#print axioms DirectedLimits.both_limits_and_not_cauchy

