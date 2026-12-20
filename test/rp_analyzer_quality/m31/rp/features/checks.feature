Feature: Clearing checkpoints
  Scenario: Reconcile the daily VA for A-HOUSE
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match

  Scenario: Check source lots after partial give-up
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match

  Scenario: Check IF readiness during CCD
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match

  Scenario: Reconcile whole shares on early exercise
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match
