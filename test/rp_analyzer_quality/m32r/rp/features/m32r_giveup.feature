Feature: Observe the M3.2-R clearing give-up checkpoint
  @giveup
  Scenario: Compare the IF give-up outcome at the recorded checkpoint
    Given a clearing book prepared for give-up
    When I submit the give-up instructions
    And I read the clearing records
    Then the give-up checkpoint should match

  @smoke
  Scenario: Verify M3.2-R ordinary-member transport
    Given a smoke clearing fixture
    When I record the smoke entries
    And I read back the smoke subtotal
    Then the smoke checkpoint should fail as expected
