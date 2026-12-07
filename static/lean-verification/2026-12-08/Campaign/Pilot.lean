import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Topology.Separation.Hausdorff
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum

namespace AsStatedLeanPilot


def TendsToZero (u : ℕ → ℝ) : Prop :=
  ∀ ε : ℝ, 0 < ε → ∃ N : ℕ, ∀ n : ℕ, N ≤ n → u n < ε


def TendsToNegInf (u : ℕ → ℝ) : Prop :=
  ∀ M : ℝ, ∃ N : ℕ, ∀ n : ℕ, N ≤ n → u n < M


structure ControlFunction (f : ℝ → ℝ) : Prop where
  monotoneOnPositive : ∀ x y : ℝ, 0 < x → 0 < y → x ≤ y → f x ≤ f y
  tendsToZero_iff_logToNegInf : ∀ u : ℕ → ℝ, (∀ n, 0 < u n) →
    (TendsToZero u ↔ TendsToNegInf (fun n => f (u n)))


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


def thetaOpen {X : Type*} (P : X → X → ℝ → ℝ) (U : Set X) : Prop :=
  ∀ x : X, x ∈ U → ∀ q : ℝ, 0 < q →
    ∃ δ : ℝ, 0 < δ ∧ ∀ y : X, P x y q < δ → y ∈ U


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


theorem theorem_3_11_ball_family_is_topology {X : Type*}
    (P : X → X → ℝ → ℝ) :
    ∃ T : TopologicalSpace X, ∀ U : Set X, T.IsOpen U ↔ thetaOpen P U := by
  refine ⟨thetaBallTopology P, ?_⟩
  intro U
  change thetaOpen P U ↔ thetaOpen P U
  exact Iff.rfl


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
  · intro x _
    simp


theorem log_is_controlFunction : ControlFunction Real.log := by
  refine ⟨?_, log_tail_iff⟩
  intro x y hx _ hxy
  exact Real.log_le_log hx hxy

end AsStatedLeanPilot

#print axioms AsStatedLeanPilot.log_tail_iff
#print axioms AsStatedLeanPilot.theorem_3_11_ball_family_is_topology
#print axioms AsStatedLeanPilot.add_is_BAction
#print axioms AsStatedLeanPilot.log_is_controlFunction
