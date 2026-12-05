import Mathlib.Analysis.Convex.Function
import Mathlib.Analysis.Convex.Topology
import Mathlib.Data.EReal.Basic
import Mathlib.LinearAlgebra.AffineSpace.AffineSubspace.Defs
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring

/-!
TA-2026-020, claim c1: scalar specialization of Theorem 2, Assumptions 1–2,
and formulation (8) in the publisher VOR. The witness uses the printed
uncertainty set Xi = {-1}; Assumptions 1–2 do not require Xi to be nonnegative.
The all-cuts predicate is expressed using upper bounds for the two scaled
conjugates, with the translation documented in the pilot review/report.
-/
namespace W55Skeleton

abbrev Pair := ℝ × ℝ

def X : Set ℝ := Set.Icc (-1 : ℝ) 1
def f (x : ℝ) : ℝ := x ^ 2
def g0 (_xy : Pair) : ℝ := 0
def g1 (xy : Pair) : ℝ := xy.2 ^ 2 + 1

def Admissible (ξ l0 l1 u0 u1 : ℝ) : Prop :=
  ξ = -1 ∧ 0 ≤ l0 ∧ 0 ≤ l1 ∧ max l0 l1 ≤ 1 ∧ u0 + u1 = 0

def B0 (x l0 u0 b0 : ℝ) : Prop :=
  ∀ y : ℝ, u0 * y - l0 * g0 (x, y) ≤ b0
def B1 (x l1 u1 b1 : ℝ) : Prop :=
  ∀ y : ℝ, u1 * y - l1 * g1 (x, y) ≤ b1

def Cut (x0 x ξ l0 l1 u0 u1 : ℝ) : Prop :=
  ∀ b0 b1, B0 x l0 u0 b0 → B1 x l1 u1 b1 →
    l1 * f x * ξ - l0 * x0 ≤ b0 + b1

def Formulation8 : Set Pair :=
  {z | z.2 ∈ X ∧ ∀ ξ l0 l1 u0 u1,
    Admissible ξ l0 l1 u0 u1 → Cut z.1 z.2 ξ l0 l1 u0 u1}

def Recourse (x ξ : ℝ) : Set ℝ :=
  {y | f x * ξ + g1 (x, y) ≤ 0}

def Z (x0 x ξ : ℝ) : Set Pair :=
  {b | ∃ y ∈ Recourse x ξ, g0 (x,y) - x0 ≤ b.1 ∧ f x * ξ + g1 (x,y) ≤ b.2}

lemma endpoint_all_cuts (x : ℝ) (hx : x ∈ X) (hsq : x ^ 2 = 1) :
    (0,x) ∈ Formulation8 := by
  refine ⟨hx, ?_⟩
  intro ξ l0 l1 u0 u1 h b0 b1 hb0 hb1
  have h0 := hb0 0
  have h1 := hb1 0
  rcases h with ⟨rfl, _, _, _, _⟩
  norm_num [g0] at h0
  norm_num [g1] at h1
  norm_num [f, hsq]
  linarith

lemma midpoint_excluded : ((0,0) : Pair) ∉ Formulation8 := by
  intro h
  have hcut := h.2 (-1) (1/4) (1/4) 0 0 (by
    norm_num [Admissible, max_def])
  have hb0 : B0 0 (1/4) 0 0 := by
    intro y
    norm_num [g0]
  have hb1 : B1 0 (1/4) 0 (-1/4) := by
    intro y
    simp only [g1, zero_mul, zero_sub]
    nlinarith [sq_nonneg y]
  have hbad := hcut 0 (-1/4) hb0 hb1
  norm_num [f] at hbad

theorem all_cuts_nonconvex : ¬ Convex ℝ Formulation8 := by
  intro hc
  have hl := endpoint_all_cuts (-1) (by norm_num [X]) (by norm_num)
  have hr := endpoint_all_cuts 1 (by norm_num [X]) (by norm_num)
  have hm := hc hl hr (a := (1/2 : ℝ)) (b := (1/2 : ℝ))
    (by norm_num) (by norm_num) (by norm_num)
  have heq : (1/2 : ℝ) • ((0,-1) : Pair) + (1/2 : ℝ) • ((0,1) : Pair) = (0,0) := by
    ext <;> norm_num
  exact midpoint_excluded (heq ▸ hm)

def formulation8FeasibleSet : Set Pair := Formulation8

theorem formulation8FeasibleSet_not_convex : ¬ Convex ℝ formulation8FeasibleSet := by
  simpa [formulation8FeasibleSet] using all_cuts_nonconvex

lemma X_convex : Convex ℝ X := convex_Icc _ _

lemma square_weighted (a b x y : ℝ) (ha : 0 ≤ a) (hb : 0 ≤ b) (hab : a + b = 1) :
    (a*x+b*y)^2 ≤ a*x^2+b*y^2 := by
  have h : a*x^2+b*y^2 - (a*x+b*y)^2 = (a*b)*(x-y)^2 := by
    rw [show b = 1 - a by linarith]
    ring
  have hp := mul_nonneg (mul_nonneg ha hb) (sq_nonneg (x-y))
  linarith

lemma assumption1_f : ConvexOn ℝ Set.univ f := by
  refine ⟨convex_univ, ?_⟩
  intro x _ y _ a b ha hb hab
  exact square_weighted a b x y ha hb hab

lemma assumption1_g0 : ConvexOn ℝ Set.univ g0 :=
  convexOn_const _ convex_univ

lemma assumption1_g1 : ConvexOn ℝ Set.univ g1 := by
  refine ⟨convex_univ, ?_⟩
  intro x _ y _ a b ha hb hab
  change (a*x.2+b*y.2)^2+1 ≤ a*(x.2^2+1)+b*(y.2^2+1)
  linarith [square_weighted a b x.2 y.2 ha hb hab]

lemma recourse_iff (x y : ℝ) (hx : x ∈ X) :
    y ∈ Recourse x (-1) ↔ x^2 = 1 ∧ y = 0 := by
  have hxl : -1 ≤ x := hx.1
  have hxu : x ≤ 1 := hx.2
  have hrs : x^2 ≤ 1 := by
    have hp := mul_nonneg (sub_nonneg.mpr hxu) (show 0 ≤ 1+x by linarith)
    nlinarith
  change x^2 * (-1) + (y^2+1) ≤ 0 ↔ x^2=1 ∧ y=0
  constructor
  · intro h
    have hxe : x^2 = 1 := by nlinarith [sq_nonneg y]
    have hye : y^2 = 0 := by nlinarith [sq_nonneg y]
    have hy : y=0 := by simpa [pow_eq_zero_iff] using hye
    exact ⟨hxe, hy⟩
  · rintro ⟨hh, rfl⟩
    norm_num [hh]

theorem assumption2_Z_closed (x0 x : ℝ) (hx : x ∈ X) :
    IsClosed (Z x0 x (-1)) := by
  by_cases hsq : x^2 = 1
  · have heq : Z x0 x (-1) = {b : Pair | -x0 ≤ b.1} ∩ {b : Pair | 0 ≤ b.2} := by
      ext b
      constructor
      · rintro ⟨y, hy, hb0, hb1⟩
        obtain ⟨_, rfl⟩ := (recourse_iff x y hx).mp hy
        refine ⟨?_, ?_⟩
        · simpa [g0] using hb0
        · simpa [f, g1, hsq] using hb1
      · rintro ⟨hb0, hb1⟩
        refine ⟨0, (recourse_iff x 0 hx).mpr ⟨hsq, rfl⟩, ?_, ?_⟩
        · simpa [g0] using hb0
        · simpa [f, g1, hsq] using hb1
    rw [heq]
    exact (isClosed_le continuous_const continuous_fst).inter
      (isClosed_le continuous_const continuous_snd)
  · have heq : Z x0 x (-1) = ∅ := by
      apply Set.eq_empty_iff_forall_notMem.mpr
      rintro b ⟨y, hy, _, _⟩
      exact hsq ((recourse_iff x y hx).mp hy).1
    rw [heq]
    exact isClosed_empty

/-- The interior in the affine span, i.e. Mathlib's intrinsic interior definition. -/
def RelativeInterior (s : Set Pair) : Set Pair :=
  (fun y : affineSpan ℝ s => (y : Pair)) '' interior ((fun y : affineSpan ℝ s => (y : Pair)) ⁻¹' s)

def EffectiveDomain (g : Pair → ℝ) : Set Pair :=
  {z | (g z : EReal) < ⊤}

lemma effective_domain_univ (g : Pair → ℝ) : EffectiveDomain g = Set.univ := by
  ext z
  simp [EffectiveDomain]

lemma assumption1_relative_interior (g : Pair → ℝ) :
    (RelativeInterior (EffectiveDomain g)).Nonempty := by
  rw [effective_domain_univ]
  let z : affineSpan ℝ (Set.univ : Set Pair) :=
    ⟨(0,0), subset_affineSpan ℝ _ (Set.mem_univ _)⟩
  refine ⟨(0,0), z, ?_, rfl⟩
  simp

def AssumptionOne : Prop :=
  ConvexOn ℝ Set.univ f ∧
  ConvexOn ℝ Set.univ g0 ∧
  ConvexOn ℝ Set.univ g1 ∧
  (RelativeInterior (EffectiveDomain g0)).Nonempty ∧
  (RelativeInterior (EffectiveDomain g1)).Nonempty

def AssumptionTwo : Prop :=
  ∀ x0 x ξ, x ∈ X → ξ ∈ ({-1} : Set ℝ) → IsClosed (Z x0 x ξ)

theorem assumption_one_holds : AssumptionOne := by
  exact ⟨assumption1_f, assumption1_g0, assumption1_g1,
    assumption1_relative_interior g0, assumption1_relative_interior g1⟩

theorem assumption_two_holds : AssumptionTwo := by
  intro x0 x ξ hx hξ
  have hξ' : ξ = (-1 : ℝ) := by simpa using hξ
  subst ξ
  exact assumption2_Z_closed x0 x hx

theorem printed_theorem2_hypotheses_hold : Convex ℝ X ∧ AssumptionOne ∧ AssumptionTwo := by
  exact ⟨X_convex, assumption_one_holds, assumption_two_holds⟩

#print axioms assumption1_relative_interior

#print axioms all_cuts_nonconvex
#print axioms printed_theorem2_hypotheses_hold
#print axioms formulation8FeasibleSet_not_convex
#print axioms assumption1_f
#print axioms assumption1_g0
#print axioms assumption1_g1
#print axioms assumption2_Z_closed

end W55Skeleton
