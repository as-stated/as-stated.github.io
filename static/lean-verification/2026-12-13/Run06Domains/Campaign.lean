import Lean

/- Finite fragment of Bianchi et al., Algorithms 3 and 8, line 2.
   false denotes action 0, true denotes action 1. At the initial state,
   each factor has m observations for action 0 and zero for action 1,
   with threshold m > 0. Thus the joint non-bootstrapped set contains
   exactly (0,0). The printed local domain requires every completion
   of a local action to belong to that joint set. -/
namespace Run06Domains

def feasible (a₁ a₂ : Bool) : Prop := a₁ = false ∧ a₂ = false
instance (a₁ a₂ : Bool) : Decidable (feasible a₁ a₂) := by
  unfold feasible
  infer_instance

def printedDomainOne (a₁ : Bool) : Prop := ∀ a₂ : Bool, feasible a₁ a₂
def printedDomainTwo (a₂ : Bool) : Prop := ∀ a₁ : Bool, feasible a₁ a₂
instance (a₁ : Bool) : Decidable (printedDomainOne a₁) := by
  unfold printedDomainOne
  infer_instance
instance (a₂ : Bool) : Decidable (printedDomainTwo a₂) := by
  unfold printedDomainTwo
  infer_instance

theorem joint_feasible : feasible false false := by decide
#print axioms Run06Domains.joint_feasible

theorem no_first_local_action : ∀ a₁ : Bool, ¬ printedDomainOne a₁ := by decide
#print axioms Run06Domains.no_first_local_action

theorem no_second_local_action : ∀ a₂ : Bool, ¬ printedDomainTwo a₂ := by decide
#print axioms Run06Domains.no_second_local_action

theorem feasible_joint_but_empty_printed_domains :
    (∃ a₁ a₂ : Bool, feasible a₁ a₂) ∧
    (∀ a₁ : Bool, ¬ printedDomainOne a₁) ∧
    (∀ a₂ : Bool, ¬ printedDomainTwo a₂) := by decide
#print axioms Run06Domains.feasible_joint_but_empty_printed_domains

end Run06Domains
