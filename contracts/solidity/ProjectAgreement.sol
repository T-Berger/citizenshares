// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.30;

/// @notice Fictional agreement decisions on the local test chain. Private files stay off-chain.
contract ProjectAgreement {
    enum Status { AwaitingEvidence, Submitted, Approved }
    address public immutable issuer;
    address public immutable reviewer;
    bytes32 public immutable projectId;
    uint256 public currentVersion;
    bytes32 public termsHash;
    bytes32 public evidenceHash;
    Status public status;
    mapping(uint256 => bytes32) public terms;
    mapping(bytes32 => bool) public decisions;
    mapping(bytes32 => uint8) public disputes;

    event TermsRecorded(uint256 indexed version, uint256 predecessor, bytes32 termsHash);
    event EvidenceSubmitted(bytes32 indexed evidenceHash, uint256 version);
    event Reviewed(bytes32 indexed decision, uint256 version, bytes32 evidence, bool accepted, bytes32 reason);
    event DisputeRecorded(bytes32 indexed decision, bool resolved, bytes32 reason);

    constructor(address issuer_, address reviewer_, bytes32 project_, uint256 version_, bytes32 termsHash_) {
        require(issuer_ != address(0) && reviewer_ != address(0), "Missing role");
        require(issuer_ != reviewer_, "Reviewer must be independent");
        require(project_ != bytes32(0) && version_ > 0 && termsHash_ != bytes32(0), "Invalid agreement");
        issuer = issuer_; reviewer = reviewer_; projectId = project_;
        currentVersion = version_; termsHash = termsHash_; terms[version_] = termsHash_;
        emit TermsRecorded(version_, 0, termsHash_);
    }

    function amend(uint256 predecessor, uint256 version, bytes32 fingerprint) external {
        require(msg.sender == issuer, "Only the issuer may amend");
        require(predecessor == currentVersion && version > predecessor && fingerprint != bytes32(0), "Invalid amendment");
        require(status != Status.Submitted, "Review pending evidence first");
        terms[version] = fingerprint; currentVersion = version; termsHash = fingerprint;
        evidenceHash = bytes32(0); status = Status.AwaitingEvidence;
        emit TermsRecorded(version, predecessor, fingerprint);
    }

    function submit(bytes32 evidence) external { submitFor(currentVersion, evidence); }

    function submitFor(uint256 version, bytes32 evidence) public {
        require(msg.sender == issuer, "Only the issuer may submit");
        require(version == currentVersion, "Unknown or superseded terms");
        require(status == Status.AwaitingEvidence, "Evidence already submitted");
        require(evidence != bytes32(0), "Missing evidence fingerprint");
        evidenceHash = evidence; status = Status.Submitted;
        emit EvidenceSubmitted(evidence, version);
    }

    function approve() external {
        decide(keccak256(abi.encode(currentVersion, evidenceHash)), true, keccak256("Commissioning approved"));
    }

    function decide(bytes32 decision, bool accept, bytes32 reason) public {
        require(msg.sender == reviewer, "Only the reviewer may approve or return evidence");
        require(status == Status.Submitted, "No pending evidence");
        require(decision != bytes32(0) && !decisions[decision] && reason != bytes32(0), "Invalid decision");
        decisions[decision] = true; status = accept ? Status.Approved : Status.AwaitingEvidence;
        emit Reviewed(decision, currentVersion, evidenceHash, accept, reason);
    }

    function dispute(bytes32 decision, bytes32 reason) external {
        require(msg.sender == issuer, "Only the issuer may dispute");
        require(decisions[decision] && disputes[decision] == 0 && reason != bytes32(0), "Invalid dispute");
        disputes[decision] = 1; emit DisputeRecorded(decision, false, reason);
    }

    function resolve(bytes32 decision, bytes32 reason) external {
        require(msg.sender == reviewer, "Only the reviewer may resolve");
        require(disputes[decision] == 1 && reason != bytes32(0), "No open dispute");
        disputes[decision] = 2; emit DisputeRecorded(decision, true, reason);
    }
}
