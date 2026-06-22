Feature: SauceDemo Login
  As a registered SauceDemo user
  I want to log in to the application
  So that I can access the product inventory

  Scenario: Valid credentials grant access to inventory
    Given I am on the SauceDemo login page
    When I log in with username "standard_user" and password "secret_sauce"
    Then I should see the inventory page

  Scenario: Invalid credentials show an error message
    Given I am on the SauceDemo login page
    When I log in with username "not_a_real_user" and password "not_a_real_password"
    Then I should see the error "Username and password do not match"
