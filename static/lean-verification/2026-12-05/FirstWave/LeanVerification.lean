import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Topology.Separation.Hausdorff
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum

/-!
# As Stated Lean verification pilot

This file formalizes the publisher's Definition 3.1, Theorem 3.11 and a
Two-point counterexample to Theorem 3.13 (TA-2026-032, claim c1).
See `REPORT.md` for the statement-by-statement translation and limits.
-/

namespace AsStatedLeanPilot

/-- Tail characterization of `u n → 0`, for positive real sequences. -/
def TendsToZero (u : ℕ → ℝ) : Prop :=
  ∀ ε : ℝ, 0 < ε → ∃ N : ℕ, ∀ n : ℕ, N ≤ n → u n < ε

/-- Tail characterization of `u n → -∞`. -/
def TendsToNegInf (u : ℕ → ℝ) : Prop :=
  ∀ M : ℝ, ∃ N : ℕ, ∀ n : ℕ, N ≤ n → u n < M

/-- The two defining conditions for a control function in the paper's class F.
The function is total in Lean, with the source domain restriction imposed in
both fields. -/
structure ControlFunction (f : ℝ → ℝ) : Prop where
  monotoneOnPositive : ∀ x y : ℝ, 0 < x → 0 < y → x ≤ y → f x ≤ f y
  tendsToZero_iff_logToNegInf : ∀ u : ℕ → ℝ, (∀ n, 0 < u n) →
    (TendsToZero u ↔ TendsToNegInf (fun n => f (u n)))

/-- The sequential axiom F2 for the real logarithm, proved directly from the
order equivalences for `Real.log` and `Real.exp`. -/
lemma log_tail_iff (u : ℕ → ℝ) (hpos : ∀ n, 0 < u n) :
    TendsToZero u ↔ TendsToNegInf (fun n => Real.log (u n)) := by
  constructor
  · intro hzero M
    obtain ⟨N, hN⟩ := hzero (Real.exp M) (Real.exp_pos M)
    exact ⟨N, fun n hn =>
      (Real.log_lt_iff_lt_exp (hpos n)).2 (hN n hn)⟩
  · intro hneg ε hε
    obtain ⟨N, hN⟩ := hneg (Real.log ε)
    exact ⟨N, fun n hn =>
      (Real.log_lt_log_iff (hpos n) hε).1 (hN n hn)⟩

/-- Definition 2.2's B-action conditions on nonnegative real inputs. -/
structure BAction (θ : ℝ → ℝ → ℝ) : Prop where
  mapsNonnegative : ∀ x y : ℝ, 0 ≤ x → 0 ≤ y → 0 ≤ θ x y
  continuousLeft : ∀ y : ℝ, Continuous (fun x : ℝ => θ x y)
  continuousRight : ∀ x : ℝ, Continuous (fun y : ℝ => θ x y)
  B1zero : θ 0 0 = 0
  B1symmetric : ∀ x y : ℝ, 0 ≤ x → 0 ≤ y → θ x y = θ y x
  B2left : ∀ x u y z : ℝ, 0 ≤ x → 0 ≤ u → 0 ≤ y → 0 ≤ z →
    x < u → y ≤ z → θ x y < θ u z
  B2right : ∀ x u y z : ℝ, 0 ≤ x → 0 ≤ u → 0 ≤ y → 0 ≤ z →
    x ≤ u → y < z → θ x y < θ u z
  B3complement : ∀ δ : ℝ,
    (∃ a b : ℝ, 0 ≤ a ∧ 0 ≤ b ∧ θ a b = δ) →
    ∀ x : ℝ, 0 ≤ x → x ≤ δ →
      ∃ y : ℝ, 0 ≤ y ∧ y ≤ δ ∧ θ x y = δ
  B4zero : ∀ x : ℝ, 0 < x → θ x 0 ≤ x

/-- Definition 3.1's two axioms, with the B-action and F conditions explicit.
`P` is total on real parameters so Lean can represent the guarded implication;
`nonnegativeOnPositive` records the source codomain `[0,∞)`. -/
structure GeneralizedThetaParametricMetric {X : Type*}
    (P : X → X → ℝ → ℝ) (θ : ℝ → ℝ → ℝ) : Prop where
  action : BAction θ
  nonnegativeOnPositive : ∀ x y p, 0 < p → 0 ≤ P x y p
  Pθ1 : ∀ x y, ((∀ p : ℝ, 0 < p → P x y p = 0) ↔ x = y)
  Pθ2 : ∃ f : ℝ → ℝ, ∃ α : ℝ,
    ControlFunction f ∧ 0 ≤ α ∧
      ∀ s p : ℝ, 0 < s → 0 < p → ∀ x ω μ : X,
        (∀ r : ℝ, 0 < r → 0 < P x ω r) →
        f (P x ω (s + p)) ≤ f (θ (P x μ s) (P μ ω p)) + α

/-- The function-space family in Theorem 3.11, using the source's
`∀ q>0, ∃ δ>0, B(x,δ,q) ⊆ U` definition. -/
def thetaOpen {X : Type*} (P : X → X → ℝ → ℝ) (U : Set X) : Prop :=
  ∀ x : X, x ∈ U → ∀ q : ℝ, 0 < q →
    ∃ δ : ℝ, 0 < δ ∧ ∀ y : X, P x y q < δ → y ∈ U

/-- The topology induced by the family in Theorem 3.11. -/
@[instance_reducible]
def thetaBallTopology {X : Type*} (P : X → X → ℝ → ℝ) : TopologicalSpace X where
  IsOpen := thetaOpen P
  isOpen_univ := by
    intro x hx q hq
    exact ⟨1, by norm_num, fun _ _ => Set.mem_univ _⟩
  isOpen_inter := by
    intro U V hU hV x hx q hq
    obtain ⟨δU, hδU, hUball⟩ := hU x hx.1 q hq
    obtain ⟨δV, hδV, hVball⟩ := hV x hx.2 q hq
    refine ⟨min δU δV, lt_min hδU hδV, ?_⟩
    intro y hy
    exact ⟨hUball y (lt_of_lt_of_le hy (min_le_left _ _)),
      hVball y (lt_of_lt_of_le hy (min_le_right _ _))⟩
  isOpen_sUnion := by
    intro S hS x hx q hq
    rcases hx with ⟨U, hUS, hxU⟩
    obtain ⟨δ, hδ, hUball⟩ := hS U hUS x hxU q hq
    refine ⟨δ, hδ, ?_⟩
    intro y hy
    exact Set.mem_sUnion.mpr ⟨U, hUS, hUball y hy⟩

/-- Theorem 3.11: the family defined by the source's ball condition is a
(topological) space. The statement is generic in `P`; no metric axiom is
needed for these topology axioms. -/
theorem theorem_3_11_ball_family_is_topology {X : Type*}
    (P : X → X → ℝ → ℝ) :
    ∃ T : TopologicalSpace X, ∀ U : Set X, T.IsOpen U ↔ thetaOpen P U := by
  refine ⟨thetaBallTopology P, ?_⟩
  intro U
  change thetaOpen P U ↔ thetaOpen P U
  exact Iff.rfl

/-- Addition on the nonnegative reals satisfies all four B-action axioms and
is continuous in each variable. -/
theorem add_is_BAction : BAction (fun x y : ℝ => x + y) := by
  constructor
  · intro x y hx hy
    exact add_nonneg hx hy
  · intro y
    change Continuous (fun x : ℝ => id x + (fun _ : ℝ => y) x)
    exact continuous_id.add continuous_const
  · intro x
    change Continuous (fun y : ℝ => (fun _ : ℝ => x) y + id y)
    exact continuous_const.add continuous_id
  · simp
  · intro x y _ _
    exact add_comm x y
  · intro x u y z _ _ _ _ hxu hyz
    linarith
  · intro x u y z _ _ _ _ hxu hyz
    linarith
  · intro δ _ x hx hxd
    refine ⟨δ - x, sub_nonneg.mpr hxd, ?_, ?_⟩
    · linarith
    · linarith
  · intro x hx
    simp

/-- `Real.log` is in the control-function class F from Definition 2.19. -/
theorem log_is_controlFunction : ControlFunction Real.log := by
  refine ⟨?_, log_tail_iff⟩
  intro x y hx hy hxy
  exact Real.log_le_log hx hxy

/-- The registered symmetric two-point witness, using `false` and `true` for
`a` and `b`. For positive `p`, the values are nonnegative; at `p=1` they are
all zero, while at `p=1/2` distinct points have distance `1/2`. -/
def twoPointP (x y : Bool) (p : ℝ) : ℝ :=
  if x = y then 0 else max (1 - p) 0

def thetaAdd (x y : ℝ) : ℝ := x + y

lemma twoPointP_at_one (x y : Bool) : twoPointP x y 1 = 0 := by
  by_cases hxy : x = y <;> simp [twoPointP, hxy]

lemma twoPointP_nonnegative (x y : Bool) (p : ℝ) (hp : 0 < p) :
    0 ≤ twoPointP x y p := by
  unfold twoPointP
  split
  · exact le_rfl
  · exact le_max_right _ _

lemma twoPointP_separates : ∀ x y : Bool,
    ((∀ p : ℝ, 0 < p → twoPointP x y p = 0) ↔ x = y) := by
  intro x y
  constructor
  · intro h
    by_contra hxy
    have hzero := h (1 / 2) (by norm_num)
    norm_num [twoPointP, hxy] at hzero
  · rintro rfl p hp
    simp [twoPointP]

/-- The registered distance satisfies every part of Definition 3.1, including
the exact universal guard in (Pθ2). The guard is impossible at parameter 1. -/
theorem twoPointP_is_generalizedThetaMetric :
    GeneralizedThetaParametricMetric twoPointP thetaAdd := by
  refine ⟨add_is_BAction, ?_, twoPointP_separates, ?_⟩
  · exact twoPointP_nonnegative
  · refine ⟨Real.log, 0, log_is_controlFunction, le_rfl, ?_⟩
    intro s p hs hp x ω μ hguard
    have hzero : twoPointP x ω 1 = 0 := twoPointP_at_one x ω
    have hpos : 0 < twoPointP x ω 1 := hguard 1 (by norm_num)
    rw [hzero] at hpos
    exact (False.elim (lt_irrefl 0 hpos))

/-- At `q=1` every open ball is the entire two-point space. -/
lemma twoPointP_ball_at_one (x y : Bool) (δ : ℝ) :
    twoPointP x y 1 < δ ↔ 0 < δ := by
  rw [twoPointP_at_one]

/-- In this topology, every open neighborhood of any point is universal. -/
lemma nonempty_open_is_universal (U : Set Bool)
    (hU : thetaOpen twoPointP U) (x : Bool) (hx : x ∈ U) : U = Set.univ := by
  obtain ⟨δ, hδ, hball⟩ := hU x hx 1 (by norm_num)
  ext y
  constructor
  · intro _
    exact Set.mem_univ y
  · intro _
    exact hball y ((twoPointP_ball_at_one x y δ).2 hδ)

/-- Theorem 3.13's Hausdorff conclusion fails for the registered two-point
witness, even though Definition 3.1 holds. -/
theorem theorem_3_13_counterexample_not_T2 :
    ¬ @T2Space Bool (thetaBallTopology twoPointP) := by
  intro hT2
  letI : TopologicalSpace Bool := thetaBallTopology twoPointP
  letI : T2Space Bool := hT2
  obtain ⟨U, V, hU, hV, hfalseU, htrueV, hdisjoint⟩ :=
    t2_separation (show false ≠ true by decide)
  have hfalseV : false ∈ V :=
    nonempty_open_is_universal V hV true htrueV ▸ Set.mem_univ false
  exact (Set.disjoint_left.mp hdisjoint) hfalseU hfalseV

#print axioms add_is_BAction
#print axioms log_is_controlFunction
#print axioms twoPointP_is_generalizedThetaMetric
#print axioms theorem_3_11_ball_family_is_topology
#print axioms theorem_3_13_counterexample_not_T2

end AsStatedLeanPilot
