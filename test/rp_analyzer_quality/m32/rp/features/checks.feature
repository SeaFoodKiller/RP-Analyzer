Feature: Observe the original clearing checkpoint
  Scenario: Compare the IF give-up status at the recorded check
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match

  Scenario: Check IF readiness during CCD
    Given a fresh clearing book
    When I submit the instructions
    And I read the clearing records
    Then the checkpoint should match
