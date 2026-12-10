import Mathlib.Analysis.Complex.Basic
import Mathlib.Analysis.Calculus.ContDiff.Operations
import Mathlib.Analysis.SpecialFunctions.ExpDeriv
import Mathlib.MeasureTheory.Integral.IntervalIntegral.FundThmCalculus
import Mathlib.Analysis.Calculus.Deriv.MeanValue
import Mathlib.Data.Matrix.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.Positivity

/-!
Run 14 R2a. A real one-susceptible, one-infected-compartment counterexample
to the zero-uniqueness sentence of Adenane et al., Theorem 6(i), p. 2739.
-/

open Set
open scoped BigOperators

noncomputable section

namespace PerronScalarBalanced

abbrev Index := Fin 1
abbrev ScalarMatrix := Matrix Index Index ℝ

def A : ScalarMatrix := fun _ _ => -1
def AS : ScalarMatrix := fun _ _ => -1
def P : ScalarMatrix := fun _ _ => 1
def B : ScalarMatrix := fun _ _ => 8/3
def C : ScalarMatrix := 0
def recruitment : ℝ := 1

def inverseNegA : ScalarMatrix := fun _ _ => 1
def G : ScalarMatrix := B * inverseNegA * P
def D (s : ℝ) : ScalarMatrix := Matrix.diagonal fun _ => s
def nextGeneration (s : ℝ) : ScalarMatrix := G * D s
def infection (s : ℝ) : ScalarMatrix := P * D s * B
def chosenSusceptible : ℝ := 3/4

def OffDiagonalNonnegative (M : ScalarMatrix) : Prop :=
  ∀ i j, i ≠ j → 0 ≤ M i j

def Eigenvalue (M : ScalarMatrix) (z : ℂ) : Prop :=
  ∃ v : Index → ℂ, v ≠ 0 ∧ ∀ i, (∑ j, (M i j : ℂ) * v j) = z * v i

def Hurwitz (M : ScalarMatrix) : Prop := ∀ z, Eigenvalue M z → z.re < 0

def Irreducible (M : ScalarMatrix) : Prop :=
  ∀ i j, Relation.TransGen (fun i j => 0 < M i j) i j

def IsSpectralRadius (M : ScalarMatrix) (r : ℝ) : Prop :=
  IsGreatest {q | ∃ z, Eigenvalue M z ∧ ‖z‖ = q} r

def infectedEquation (s : ℝ) (v : Index → ℝ) : Prop :=
  ∀ i, (∑ j, (A i j + infection s i j) * v j) = 0

def susceptibleRhs (s i : ℝ) : ℝ :=
  recruitment + AS 0 0 * s - s * B 0 0 * i + C 0 0 * i

def infectedRhs (s i : ℝ) : ℝ :=
  P 0 0 * s * B 0 0 * i + A 0 0 * i

def inSimplex (s i : ℝ) : Prop := 0 ≤ s ∧ 0 ≤ i ∧ s+i ≤ 1

def Solves (S I : ℝ → ℝ) (T : ℝ) : Prop :=
  ∀ t ∈ Ioo 0 T,
    HasDerivAt S (susceptibleRhs (S t) (I t)) t ∧
    HasDerivAt I (infectedRhs (S t) (I t)) t

private theorem eigenScalar (M : ScalarMatrix) (z : ℂ) :
    Eigenvalue M z ↔ z = (M 0 0 : ℂ) := by
  constructor
  · rintro ⟨v, hv, he⟩
    have hv0 : v 0 ≠ 0 := by
      intro h0
      apply hv
      funext i
      have hi : i = 0 := Subsingleton.elim _ _
      simpa [hi] using h0
    have h := he 0
    rw [Fin.sum_univ_one] at h
    exact (mul_right_cancel₀ hv0 h).symm
  · intro hz
    subst z
    refine ⟨fun _ => 1, ?_, ?_⟩
    · intro he
      exact one_ne_zero (congrArg (fun v : Index → ℂ => v 0) he)
    · intro i
      have hi : i = 0 := Subsingleton.elim _ _
      subst i
      simp

private theorem inverseProof :
    (-A) * inverseNegA = 1 ∧ inverseNegA * (-A) = 1 := by
  constructor <;> ext i j
  all_goals
    have hij : i = j := Subsingleton.elim _ _
    subst j
    simp [A, inverseNegA, Matrix.mul_apply]

private theorem Gentry (i j : Index) : G i j = 8/3 := by
  norm_num [G, B, inverseNegA, P, Matrix.mul_apply, Fin.sum_univ_one]

private theorem nextGenEntry (s : ℝ) (i j : Index) :
    nextGeneration s i j = (8/3)*s := by
  have hi : i = 0 := Subsingleton.elim _ _
  have hj : j = 0 := Subsingleton.elim _ _
  subst i j
  simp [nextGeneration, D, Matrix.mul_apply, Gentry]

private theorem infectionEntry (s : ℝ) (i j : Index) :
    infection s i j = (8/3)*s := by
  have hi : i = 0 := Subsingleton.elim _ _
  have hj : j = 0 := Subsingleton.elim _ _
  subst i j
  simp [infection, D, Matrix.mul_apply, P, B, mul_comm]

private theorem stableMatrices :
    OffDiagonalNonnegative A ∧ Hurwitz A ∧ OffDiagonalNonnegative AS ∧ Hurwitz AS := by
  have hoff (M : ScalarMatrix) : OffDiagonalNonnegative M := by
    intro i j hij
    exact (hij (Subsingleton.elim _ _)).elim
  have hA : Hurwitz A := by
    intro z hz
    rw [(eigenScalar A z).1 hz]
    norm_num [A]
  have hAS : Hurwitz AS := by
    intro z hz
    rw [(eigenScalar AS z).1 hz]
    norm_num [AS]
  exact ⟨hoff A, hA, hoff AS, hAS⟩

private theorem spectralRadiusProof : IsSpectralRadius (nextGeneration chosenSusceptible) 2 := by
  let M := nextGeneration chosenSusceptible
  have hentry : M 0 0 = 2 := by
    norm_num [M, chosenSusceptible, nextGenEntry]
  have hnorm : ‖(M 0 0 : ℂ)‖ = (2:ℝ) := by
    rw [Complex.norm_real, hentry]
    norm_num
  constructor
  · exact ⟨(M 0 0 : ℂ), (eigenScalar M _).2 rfl, hnorm⟩
  · intro r hr
    obtain ⟨z, he, hval⟩ := hr
    rw [(eigenScalar M z).1 he, hnorm] at hval
    exact le_of_eq hval.symm

private theorem uniqueKernel (v : Index → ℝ) :
    infectedEquation chosenSusceptible v ↔ v = 0 := by
  constructor
  · intro h
    have hv := h 0
    norm_num [Fin.sum_univ_one, A, infectionEntry, chosenSusceptible] at hv
    funext i
    have hi : i = 0 := Subsingleton.elim _ _
    simpa [hi] using hv
  · rintro rfl i
    simp

private theorem linearPreservesNonnegativity {a b y : ℝ → ℝ} {T : ℝ}
    (ha : Continuous a) (hy : Continuous y) (hT : 0 ≤ T) (hy0 : 0 ≤ y 0)
    (hEq : ∀ u ∈ Ioo 0 T, HasDerivAt y (a u * y u + b u) u)
    (hb : ∀ u ∈ Ioo 0 T, 0 ≤ b u) :
    ∀ t ∈ Icc 0 T, 0 ≤ y t := by
  let F (u : ℝ) := ∫ τ in (0 : ℝ)..u, a τ
  let w (u : ℝ) := Real.exp (-F u)
  let q (u : ℝ) := w u * y u
  have hF (u : ℝ) : HasDerivAt F (a u) u :=
    (ha.integral_hasStrictDerivAt 0 u).hasDerivAt
  have hw (u : ℝ) : HasDerivAt w (w u * (-a u)) u := (hF u).neg.exp
  have hqc : Continuous q :=
    (continuous_iff_continuousAt.2 fun u => (hw u).continuousAt).mul hy
  have hq (u : ℝ) (hu : u ∈ Ioo 0 T) : HasDerivAt q (w u * b u) u := by
    convert (hw u).mul (hEq u hu) using 1
    ring
  have hm : MonotoneOn q (Icc 0 T) := by
    apply monotoneOn_of_deriv_nonneg (convex_Icc _ _) hqc.continuousOn
    · intro u hu
      rw [interior_Icc] at hu
      exact (hq u hu).differentiableAt.differentiableWithinAt
    · intro u hu
      rw [interior_Icc] at hu
      rw [(hq u hu).deriv]
      exact mul_nonneg (Real.exp_pos _).le (hb u hu)
  intro t ht
  have htq := hm (show (0:ℝ) ∈ Icc 0 T from ⟨le_rfl,hT⟩) ht ht.1
  have hq0 : q 0 = y 0 := by
    simp [q, w, F]
  rw [hq0] at htq
  have hnn : 0 ≤ w t * y t := le_trans hy0 htq
  exact (mul_nonneg_iff_of_pos_left (Real.exp_pos _)).1 hnn

private theorem orthantInvariance {S I : ℝ → ℝ} {T : ℝ}
    (hS : Continuous S) (hI : Continuous I) (hT : 0 ≤ T)
    (hS0 : 0 ≤ S 0) (hI0 : 0 ≤ I 0) (hd : Solves S I T) :
    ∀ t ∈ Icc 0 T, 0 ≤ S t ∧ 0 ≤ I t := by
  have proofS : ∀ t ∈ Icc 0 T, 0 ≤ S t := by
    apply linearPreservesNonnegativity
      (a := fun u => -1 - (8/3 : ℝ)*I u) (b := fun _ => 1)
      (continuous_const.sub (continuous_const.mul hI)) hS hT hS0
    · intro u hu
      convert (hd u hu).1 using 1
      simp [susceptibleRhs, recruitment, AS, B, C]
      ring
    · intro u hu
      norm_num
  have proofI : ∀ t ∈ Icc 0 T, 0 ≤ I t := by
    apply linearPreservesNonnegativity
      (a := fun u => -1 + (8/3 : ℝ)*S u) (b := fun _ => 0)
      (continuous_const.add (continuous_const.mul hS)) hI hT hI0
    · intro u hu
      convert (hd u hu).2 using 1
      simp [infectedRhs, P, B, A]
      ring
    · intro u hu
      exact le_rfl
  exact fun t ht => ⟨proofS t ht, proofI t ht⟩

private theorem simplexInvariance {S I : ℝ → ℝ} {T : ℝ}
    (hS : Continuous S) (hI : Continuous I) (hT : 0 ≤ T)
    (h0 : inSimplex (S 0) (I 0)) (hd : Solves S I T) :
    ∀ t ∈ Icc 0 T, inSimplex (S t) (I t) := by
  let y (t : ℝ) := 1 - (S t + I t)
  have hy : Continuous y := continuous_const.sub (hS.add hI)
  have hy0 : 0 ≤ y 0 := sub_nonneg.2 h0.2.2
  have proofY : ∀ t ∈ Icc 0 T, 0 ≤ y t := by
    apply linearPreservesNonnegativity (a := fun _ => -1) (b := fun _ => 0)
      continuous_const hy hT hy0
    · intro u hu
      have hs := (hd u hu).1
      have hi := (hd u hu).2
      convert (hs.add hi).const_sub 1 using 1
      simp [y, susceptibleRhs, infectedRhs, recruitment, AS, P, B, A, C]
      ring
    · intro u hu
      exact le_rfl
  intro t ht
  obtain ⟨hs, hi⟩ := orthantInvariance hS hI hT h0.1 h0.2.1 hd t ht
  exact ⟨hs, hi, sub_nonneg.1 (proofY t ht)⟩

theorem sourceWitness :
    OffDiagonalNonnegative A ∧ Hurwitz A ∧
    OffDiagonalNonnegative AS ∧ Hurwitz AS ∧ 0 < recruitment ∧ C = 0 ∧
    (∀ i j, 0 < B i j) ∧ (∀ i j, 0 ≤ P i j) ∧
    (∀ j, ∑ i, P i j = 1) ∧ (∀ i, 0 < P i 0) ∧
    (∀ s : ℝ, 0 ≤ s → ∀ i j, 0 ≤ infection s i j) ∧
    (-A) * inverseNegA = 1 ∧ inverseNegA * (-A) = 1 ∧
    Irreducible G ∧
    ContDiff ℝ 1 (fun p : ℝ × ℝ => (susceptibleRhs p.1 p.2, infectedRhs p.1 p.2)) ∧
    (∀ s : ℝ, susceptibleRhs s 0 = 0 ↔ s = 1) ∧
    (∀ S I T, Continuous S → Continuous I → 0 ≤ T →
      0 ≤ S 0 → 0 ≤ I 0 → Solves S I T →
      ∀ t ∈ Icc 0 T, 0 ≤ S t ∧ 0 ≤ I t) ∧
    (∀ S I T, Continuous S → Continuous I → 0 ≤ T →
      inSimplex (S 0) (I 0) → Solves S I T →
      ∀ t ∈ Icc 0 T, inSimplex (S t) (I t)) ∧
    0 < chosenSusceptible ∧ (∃ i : ℝ, 0 < i ∧ inSimplex chosenSusceptible i) ∧
    IsSpectralRadius (nextGeneration chosenSusceptible) 2 ∧
    ¬ ((2:ℝ) < 1) ∧
    (∀ v : Index → ℝ, infectedEquation chosenSusceptible v ↔ v = 0) := by
  obtain ⟨h₁,h₂,h₃,h₄⟩ := stableMatrices
  obtain ⟨hinv₁,hinv₂⟩ := inverseProof
  refine ⟨h₁,h₂,h₃,h₄,by norm_num [recruitment],rfl,
    ?_,?_,?_,?_,?_,hinv₁,hinv₂,?_,?_,?_,
    fun _ _ _ => orthantInvariance, fun _ _ _ => simplexInvariance,
    by norm_num [chosenSusceptible],?_,spectralRadiusProof,by norm_num,uniqueKernel⟩
  · intro i j
    norm_num [B]
  · intro i j
    norm_num [P]
  · intro j
    norm_num [P, Fin.sum_univ_one]
  · intro i
    norm_num [P]
  · intro s hs i j
    rw [infectionEntry]
    positivity
  · intro i j
    apply Relation.TransGen.single
    rw [Gentry]
    norm_num
  · unfold susceptibleRhs infectedRhs
    fun_prop
  · intro s
    norm_num [susceptibleRhs, recruitment, AS]
    constructor <;> intro h <;> linarith
  · exact ⟨1/8, by norm_num [inSimplex, chosenSusceptible]⟩

end PerronScalarBalanced

end

#print axioms PerronScalarBalanced.sourceWitness

