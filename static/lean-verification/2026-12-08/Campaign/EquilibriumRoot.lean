import Mathlib.Analysis.SpecialFunctions.Log.Basic
import Mathlib.Tactic.NormNum
import Mathlib.Tactic.Linarith
import Mathlib.Tactic.FinCases
import Mathlib.Algebra.BigOperators.Fin

namespace EquilibriumRoot

noncomputable section

def nFlow (p n : ℝ) := n*(1-n) + (12/5)*p
def pFlow (p r : ℝ) := p*(1-p) - (1/10)*p - 40*p*r/(1+10*p)
def rFlow (p r : ℝ) := 20*p*r/(1+10*p) - r
def printedRoot (sgn : ℝ) : ℝ :=
  (1 + sgn * Real.sqrt (1 - 4*(12/5)*(1/10)))/2

theorem printed_roots_fail_equilibrium_balance :
    (0 : ℝ) < 1/10 ∧ (0 : ℝ) < 1/25 ∧ pFlow (1/10) (1/25) = 0 ∧
    rFlow (1/10) (1/25) = 0 ∧
    0 < printedRoot 1 ∧ 0 < printedRoot (-1) ∧
    nFlow (1/10) (printedRoot 1) = 12/25 ∧
    nFlow (1/10) (printedRoot (-1)) = 12/25 ∧
    nFlow (1/10) (6/5) = 0 := by
  have hs : Real.sqrt (1 - 4*(12/5)*(1/10)) = 1/5 := by
    rw [show (1-4*(12/5)*(1/10) : ℝ) = (1/5)^2 by norm_num, Real.sqrt_sq (by norm_num)]
  simp only [printedRoot,hs]
  norm_num [nFlow,pFlow,rFlow]

end

end EquilibriumRoot

#print axioms EquilibriumRoot.printed_roots_fail_equilibrium_balance
