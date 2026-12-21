Feature: Transport diagnostic
  Scenario: Check a subtotal
    Given the numbers 2 and 3
    When I add them
    And I display the sum
    Then my subtotal should match
