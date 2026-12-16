From Diff Require Import Harness Regression.
Import ListNotations.
Open Scope Z_scope.

Definition result := (0 :: 0x40000104 :: 3 :: tl base).
Example reject_each_corrupt_field :
  forallb (fun i => negb (same result (amend result [(i, 99999)])))
          (seq 0 67) = true.
Proof. vm_compute. reflexivity. Qed.

Example reject_bad_add :
  agrees [0x8b020020] base 1 (0 :: 0x40000104 :: 2 :: tl base) = false.
Proof. vm_compute. reflexivity. Qed.

Example exclusive_has_two_outcomes :
  List.length (outcomes [0xc85ffe84; 0xc805fe82] base 2) = 2%nat.
Proof. vm_compute. reflexivity. Qed.
