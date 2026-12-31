Feature: Wenmode's ratified GitHub-profile AST decisions
  The snapshot contract relies on four parser decisions from ADR-004. These
  scenarios parse decision evidence through Wenmode's public GitHub-profile
  parser; the package's public parse surface arrives with roadmap 2.1.1.

  Scenario Outline: Ordinary reference forms resolve to the same link
    Given the decision evidence "<evidence>"
    When the evidence is parsed through the public Wenmode parser
    Then the tree holds one link to "/u" titled "t"
    And the tree holds no definition, reference, identifier, or label member

    Examples:
      | evidence                   |
      | link-direct                |
      | link-full-reference-before |
      | link-full-reference-after  |
      | link-collapsed-reference   |
      | link-shortcut-reference    |

  Scenario: An unresolved reference image stays literal text
    Given the decision evidence "image-unresolved-reference"
    When the evidence is parsed through the public Wenmode parser
    Then the tree holds no link or image node
    And the paragraph text equals the source line

  Scenario: Footnote labels keep the definition's spelling
    Given the decision evidence "footnote-label-from-definition"
    When the evidence is parsed through the public Wenmode parser
    Then every footnote node has identifier "note" and label "Note"

  Scenario: Falsy and empty members are kept while absent ones stay absent
    Given the decision evidence "list-falsy-members"
    When the evidence is parsed through the public Wenmode parser
    Then no member anywhere in the tree is null
    And the ordered list starts at 0 and the task item is unchecked

  Scenario: Disallowed tags nested in a type-1 block stay unescaped
    Given the decision evidence "html-type1-pre-nested-iframe"
    When the evidence is parsed through the public Wenmode parser
    Then the tree is one unescaped html node equal to the source

  Scenario: Disallowed tags inside an allowed block escape the whole node
    Given the decision evidence "html-allowed-block-nested-script"
    When the evidence is parsed through the public Wenmode parser
    Then the single html node is marked escaped
