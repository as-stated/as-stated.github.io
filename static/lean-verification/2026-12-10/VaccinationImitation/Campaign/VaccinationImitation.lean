import Mathlib.Analysis.Calculus.ContDiff.Operations
import Mathlib.Analysis.Calculus.Deriv.Inv
import Mathlib.Analysis.Real.Sqrt
import Mathlib.LinearAlgebra.Matrix.Determinant.Basic
import Mathlib.LinearAlgebra.Matrix.Notation
import Mathlib.Topology.Order.IntermediateValue
import Mathlib.Tactic.FinCases
import Mathlib.Tactic.FunProp
import Mathlib.Tactic.LinearCombination
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Ring

namespace VaccinationImitation

open ContinuousLinearMap Set

noncomputable section

abbrev State := Fin 3 → ℝ

def e : ℝ := 1 / 2
def alpha : ℝ := 1 / 4
def sigma : ℝ := 1 / 2
def R₀ : ℝ := 3
def k : ℝ := 1
def r : ℝ := 1 / 8

def equilibrium : State := ![1 / 6, 1 / 2, 1 / 2]
def susceptible (x : State) : ℝ := x 0
def infectious (x : State) : ℝ := x 1
def uptake (x : State) : ℝ := x 2
def recovered (x : State) : ℝ := 1 - susceptible x - infectious x

def denominator (i : ℝ) : ℝ := (R₀ * i + e) * (sigma * R₀ * i + e + alpha)
def payoff (i : ℝ) : ℝ := e * (1 - sigma) * R₀ * i / denominator i

def susceptibleRate (x : State) : ℝ :=
  e * (1 - uptake x) - R₀ * infectious x * susceptible x - e * susceptible x + alpha * recovered x

def infectiousRate (x : State) : ℝ :=
  R₀ * infectious x * susceptible x + sigma * R₀ * infectious x * recovered x - infectious x

def uptakeRate (x : State) : ℝ :=
  k * uptake x * (1 - uptake x) * (payoff (infectious x) - r)

def vectorField (x : State) : State := ![susceptibleRate x, infectiousRate x, uptakeRate x]

def b₂ : ℝ := sigma * r * R₀ ^ 2
def b₁ : ℝ := R₀ * (r * (e + alpha + e * sigma) - e * (1 - sigma))
def b₀ : ℝ := e * r * (e + alpha)
def endemicQ (i : ℝ) : ℝ := b₂ * i ^ 2 + b₁ * i + b₀
def upperRoot : ℝ := (-b₁ + Real.sqrt (b₁ ^ 2 - 4 * b₂ * b₀)) / (2 * b₂)

def endemicP (p i : ℝ) : ℝ :=
  sigma * R₀ ^ 2 * i ^ 2 + R₀ * (1 - sigma * R₀ + e * sigma + alpha) * i +
    ((1 - R₀) * (e + alpha) + p * R₀ * e * (1 - sigma))

def AdmissibleParameters : Prop :=
    0 < e ∧ e < 1 ∧ 0 ≤ alpha ∧ 0 < sigma ∧ sigma < 1 ∧
      1 < R₀ ∧ 0 < k ∧ 0 < r ∧ r < 1

theorem parameterRanges : AdmissibleParameters := by
  norm_num [AdmissibleParameters, e, alpha, sigma, R₀, k, r]

def StrictInterior (x : State) : Prop :=
  0 < susceptible x ∧ 0 < infectious x ∧ 0 < recovered x ∧ 0 < uptake x ∧ uptake x < 1

theorem strictInterior : StrictInterior equilibrium := by
  norm_num [StrictInterior, equilibrium, susceptible, infectious, recovered, uptake]

theorem equation25Equilibrium : vectorField equilibrium = 0 := by
  funext row
  fin_cases row <;>
    norm_num [vectorField, susceptibleRate, infectiousRate, uptakeRate, payoff, denominator,
      equilibrium, susceptible, infectious, recovered, uptake, e, alpha, sigma, R₀, k, r]

theorem qFactorization (i : ℝ) :
    endemicQ i = (9 / 16) * (i - 1 / 6) * (i - 1 / 2) := by
  norm_num [endemicQ, b₂, b₁, b₀, e, alpha, sigma, R₀, r]
  ring

theorem feasibleSimpleUpperRoot :
    0 < b₂ ∧ 0 < b₁ ^ 2 - 4 * b₂ * b₀ ∧
    infectious equilibrium = upperRoot ∧
    endemicQ (infectious equilibrium) = 0 ∧
    endemicP (uptake equilibrium) (infectious equilibrium) = 0 ∧
    max 0 (1 - 1 / (sigma * R₀)) < infectious equilibrium ∧
    infectious equilibrium ≤ 1 - 1 / R₀ ∧
    0 < 2 * b₂ * infectious equilibrium + b₁ := by
  have hsq : Real.sqrt (9 / 256 : ℝ) = 3 / 16 := by
    rw [Real.sqrt_eq_iff_mul_self_eq_of_pos (by norm_num : (0 : ℝ) < 3 / 16)]
    norm_num
  norm_num [endemicP, endemicQ, upperRoot, b₂, b₁, b₀, e, alpha, sigma, R₀, r,
    susceptible, infectious, uptake, equilibrium, max_def, hsq]

theorem payoffDerivative :
    HasDerivAt payoff (-1 / 16) (infectious equilibrium) := by
  let i := infectious equilibrium
  have h := hasDerivAt_id i
  have h₁ : HasDerivAt (fun x => R₀ * x + e) (R₀ * 1) i := (h.const_mul R₀).add_const e
  have h₂ : HasDerivAt (fun x => sigma * R₀ * x + e + alpha) ((sigma * R₀) * 1) i :=
    ((h.const_mul (sigma * R₀)).add_const e).add_const alpha
  have hN : HasDerivAt (fun x => e * (1 - sigma) * R₀ * x) ((e * (1 - sigma) * R₀) * 1) i :=
    h.const_mul _
  have hD : denominator i ≠ 0 := by
    norm_num [i, denominator, R₀, e, sigma, alpha, infectious, equilibrium]
  have hπ := hN.fun_div (h₁.fun_mul h₂) hD
  change HasDerivAt (fun y => e * (1 - sigma) * R₀ * y /
      ((R₀ * y + e) * (sigma * R₀ * y + e + alpha))) (-1 / 16) i
  convert hπ using 1
  norm_num [i, R₀, e, sigma, alpha, infectious, equilibrium]

def coord (j : Fin 3) : State →L[ℝ] ℝ := ContinuousLinearMap.proj j

def derivativeMap : State →L[ℝ] State := ContinuousLinearMap.pi
  ![(-9 / 4 : ℝ) • coord 0 + (-3 / 4 : ℝ) • coord 1 + (-1 / 2 : ℝ) • coord 2,
    (3 / 4 : ℝ) • coord 0 + (-3 / 4 : ℝ) • coord 1,
    (-1 / 64 : ℝ) • coord 1]

theorem fieldHasDerivative : HasFDerivAt vectorField derivativeMap equilibrium := by
  have hs : HasFDerivAt susceptible (coord 0) equilibrium := hasFDerivAt_apply 0 equilibrium
  have hi : HasFDerivAt infectious (coord 1) equilibrium := hasFDerivAt_apply 1 equilibrium
  have hp : HasFDerivAt uptake (coord 2) equilibrium := hasFDerivAt_apply 2 equilibrium
  have hR : HasFDerivAt recovered ((-coord 0) - coord 1) equilibrium := (hs.const_sub 1).sub hi
  have hS := ((((hp.const_sub 1).const_mul e).sub ((hi.const_mul R₀).fun_mul hs)).sub
      (hs.const_mul e)).add (hR.const_mul alpha)
  have hI := (((hi.const_mul R₀).fun_mul hs).add
      ((hi.const_mul (sigma * R₀)).fun_mul hR)).sub hi
  have hpay := payoffDerivative.hasFDerivAt.comp equilibrium hi
  have hU := ((hp.const_mul k).fun_mul (hp.const_sub 1)).fun_mul (hpay.sub_const r)
  apply hasFDerivAt_pi''
  intro j
  fin_cases j
  · refine hS.congr_fderiv ?_
    apply ContinuousLinearMap.ext
    intro v
    simp [derivativeMap, coord, equilibrium, susceptible, infectious, e, alpha, R₀]
    ring
  · refine hI.congr_fderiv ?_
    apply ContinuousLinearMap.ext
    intro v
    simp [derivativeMap, coord, equilibrium, susceptible, infectious, recovered, sigma, R₀]
    ring
  · refine hU.congr_fderiv ?_
    apply ContinuousLinearMap.ext
    intro v
    norm_num [derivativeMap, coord, equilibrium, infectious, uptake, payoff, denominator,
      k, r, R₀, e, sigma, alpha]
    ring

theorem fieldSmoothAtEquilibrium : ContDiffAt ℝ 1 vectorField equilibrium := by
  apply contDiffAt_pi.2
  intro j
  fin_cases j
  · change ContDiffAt ℝ 1 susceptibleRate equilibrium
    unfold susceptibleRate recovered susceptible infectious uptake
    fun_prop
  · change ContDiffAt ℝ 1 infectiousRate equilibrium
    unfold infectiousRate recovered susceptible infectious
    fun_prop
  · change ContDiffAt ℝ 1 uptakeRate equilibrium
    unfold uptakeRate payoff denominator uptake infectious
    fun_prop (disch := norm_num [equilibrium, e, alpha, sigma, R₀])

def jacobian : Matrix (Fin 3) (Fin 3) ℝ :=
  fun row col => fderiv ℝ vectorField equilibrium (Pi.single col 1) row

theorem actualJacobian :
    jacobian = !![-9 / 4, -3 / 4, -1 / 2; 3 / 4, -3 / 4, 0; 0, -1 / 64, 0] := by
  ext row col
  fin_cases row <;> fin_cases col <;>
    norm_num [jacobian, fieldHasDerivative.fderiv, derivativeMap, coord, Pi.single_apply]

def actualCharacteristic (rate : ℝ) : ℝ :=
  Matrix.det (rate • (1 : Matrix (Fin 3) (Fin 3) ℝ) - jacobian)

theorem actualCharacteristicFormula (rate : ℝ) :
    actualCharacteristic rate = rate ^ 3 + 3 * rate ^ 2 + (9 / 4) * rate - 3 / 512 := by
  simp [actualCharacteristic, Matrix.det_fin_three, actualJacobian, Matrix.sub_apply, Matrix.smul_apply]
  ring

def printedD₂ : ℝ := infectious equilibrium * R₀ * (sigma + 1) + alpha + e
def printedD₁ : ℝ :=
  infectious equilibrium ^ 2 * R₀ ^ 2 * sigma +
    infectious equilibrium * R₀ * sigma * (alpha + e) +
    infectious equilibrium * R₀ * (1 - sigma) * (R₀ * susceptible equilibrium + alpha)
def printedD₀ : ℝ :=
  (1 - sigma) * k * uptake equilibrium * (1 - uptake equilibrium) *
    (R₀ * e * infectious equilibrium * (2 * b₂ * infectious equilibrium + b₁)) /
    denominator (infectious equilibrium)

theorem displayedTestPasses :
    printedD₂ = 3 ∧ printedD₁ = 9 / 4 ∧ printedD₀ = 3 / 512 ∧
    0 < printedD₂ ∧ 0 < printedD₁ ∧ 0 < printedD₀ ∧
    printedD₁ * printedD₂ - printedD₀ = 3453 / 512 ∧
    0 < printedD₁ * printedD₂ - printedD₀ := by
  norm_num [printedD₀, printedD₁, printedD₂, b₂, b₁, denominator, e, alpha, sigma, R₀,
    k, r, infectious, uptake, susceptible, equilibrium]

theorem positiveRealCharacteristicRoot :
    ∃ rate ∈ Ioo (0 : ℝ) (1 / 100), actualCharacteristic rate = 0 := by
  have hcont : Continuous actualCharacteristic := by
    simp only [funext actualCharacteristicFormula]
    fun_prop
  have h₀ : actualCharacteristic 0 < 0 := by norm_num [actualCharacteristicFormula]
  have h₁ : 0 < actualCharacteristic (1 / 100) := by norm_num [actualCharacteristicFormula]
  obtain ⟨rate, hrate, hroot⟩ := intermediate_value_Icc (by norm_num : (0 : ℝ) ≤ 1 / 100)
    hcont.continuousOn (show 0 ∈ Icc (actualCharacteristic 0) (actualCharacteristic (1 / 100))
      from ⟨h₀.le, h₁.le⟩)
  refine ⟨rate, ⟨?_, ?_⟩, hroot⟩
  · apply lt_of_le_of_ne hrate.1
    intro heq
    subst rate
    exact h₀.ne hroot
  · apply lt_of_le_of_ne hrate.2
    intro heq
    rw [heq] at hroot
    exact h₁.ne' hroot

theorem positiveRealEigenvalue :
    ∃ rate ∈ Ioo (0 : ℝ) (1 / 100), ∃ v : State, v ≠ 0 ∧ jacobian.mulVec v = rate • v := by
  obtain ⟨rate, hrate, hroot⟩ := positiveRealCharacteristicRoot
  rw [actualCharacteristicFormula] at hroot
  let v : State := ![(4 / 3) * (rate + 3 / 4) * rate, rate, -1 / 64]
  refine ⟨rate, hrate, v, ?_, ?_⟩
  · intro heq
    have hz := congrFun heq (2 : Fin 3)
    norm_num [v] at hz
  · funext row
    fin_cases row
    · simp [actualJacobian, Matrix.mulVec, dotProduct, Fin.sum_univ_three, v]
      linear_combination -(4 / 3) * hroot
    · simp [actualJacobian, Matrix.mulVec, dotProduct, Fin.sum_univ_three, v]
      ring
    · simp [actualJacobian, Matrix.mulVec, dotProduct, Fin.sum_univ_three, v]
      ring

theorem sourceWitness :
    AdmissibleParameters ∧ StrictInterior equilibrium ∧
    vectorField equilibrium = 0 ∧ ContDiffAt ℝ 1 vectorField equilibrium ∧
    infectious equilibrium = upperRoot ∧ 0 < 2 * b₂ * infectious equilibrium + b₁ ∧
    0 < printedD₁ * printedD₂ - printedD₀ ∧
    actualCharacteristic 0 = -printedD₀ ∧
    (∃ rate ∈ Ioo (0 : ℝ) (1 / 100), ∃ v : State, v ≠ 0 ∧ jacobian.mulVec v = rate • v) := by
  exact ⟨parameterRanges, strictInterior, equation25Equilibrium, fieldSmoothAtEquilibrium,
    feasibleSimpleUpperRoot.2.2.1,
    feasibleSimpleUpperRoot.2.2.2.2.2.2.2, displayedTestPasses.2.2.2.2.2.2.2,
    by norm_num [actualCharacteristicFormula, displayedTestPasses.2.2.1],
    positiveRealEigenvalue⟩

#print axioms VaccinationImitation.parameterRanges
#print axioms VaccinationImitation.strictInterior
#print axioms VaccinationImitation.equation25Equilibrium
#print axioms VaccinationImitation.qFactorization
#print axioms VaccinationImitation.feasibleSimpleUpperRoot
#print axioms VaccinationImitation.payoffDerivative
#print axioms VaccinationImitation.fieldHasDerivative
#print axioms VaccinationImitation.fieldSmoothAtEquilibrium
#print axioms VaccinationImitation.actualJacobian
#print axioms VaccinationImitation.actualCharacteristicFormula
#print axioms VaccinationImitation.displayedTestPasses
#print axioms VaccinationImitation.positiveRealCharacteristicRoot
#print axioms VaccinationImitation.positiveRealEigenvalue
#print axioms VaccinationImitation.sourceWitness

end

end VaccinationImitation
