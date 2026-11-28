// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.30;

/// @notice Records the commissioning decision for one fictional project and archived offer.
contract ProjectAgreement {
    enum Status { AwaitingEvidence, Submitted, Approved }

    address public immutable issuer;
    address public immutable reviewer;
    bytes32 public immutable termsHash;
    bytes32 public evidenceHash;
    Status public status;

    event EvidenceSubmitted(bytes32 indexed evidenceHash);
    event CommissioningApproved(bytes32 indexed evidenceHash);

    constructor(address issuer_, address reviewer_, bytes32 termsHash_) {
        require(issuer_ != address(0) && reviewer_ != address(0), "Missing role");
        require(issuer_ != reviewer_, "Reviewer must be independent");
        require(termsHash_ != bytes32(0), "Missing terms fingerprint");
        issuer = issuer_;
        reviewer = reviewer_;
        termsHash = termsHash_;
    }

    function submit(bytes32 evidenceHash_) external {
        require(msg.sender == issuer, "Only the issuer may submit");
        require(status == Status.AwaitingEvidence, "Evidence already submitted");
        require(evidenceHash_ != bytes32(0), "Missing evidence fingerprint");
        evidenceHash = evidenceHash_;
        status = Status.Submitted;
        emit EvidenceSubmitted(evidenceHash_);
    }

    function approve() external {
        require(msg.sender == reviewer, "Only the reviewer may approve");
        require(status == Status.Submitted, "No pending evidence");
        status = Status.Approved;
        emit CommissioningApproved(evidenceHash);
    }
}
