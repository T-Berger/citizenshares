// SPDX-License-Identifier: UNLICENSED
pragma solidity 0.8.30;

/// @notice A single class of fictional shares in the Mill roof solar rehearsal.
contract ShareRegister {
    address public immutable registrar;
    uint256 public immutable cap;
    uint256 public totalIssued;
    mapping(address => uint256) public balanceOf;

    struct Allotment {
        address holder;
        uint256 units;
    }

    mapping(bytes32 => Allotment) private allotments;
    struct Transfer { address from; address to; uint256 units; }
    mapping(bytes32 => Transfer) private transfers;
    mapping(bytes32 => bytes32) private operations;
    mapping(bytes32 => bool) public corrected;
    event TransferRecorded(bytes32 indexed instruction, address from, address to, uint256 units);
    event TransferCorrected(bytes32 indexed instruction, bytes32 indexed original);
    event IssueCorrected(bytes32 indexed instruction, bytes32 indexed original, uint256 previous, uint256 replacement);
    event SharesIssued(bytes32 indexed instruction, address indexed holder, uint256 units);

    constructor(address registrar_, uint256 cap_) {
        require(registrar_ != address(0) && cap_ > 0, "Invalid register configuration");
        registrar = registrar_;
        cap = cap_;
    }

    function issue(bytes32 instruction, address holder, uint256 units) external {
        require(msg.sender == registrar, "Only the registrar may issue");
        require(instruction != bytes32(0) && holder != address(0) && units > 0, "Invalid allotment");

        require(operations[instruction] == bytes32(0), "Instruction conflicts");
        Allotment storage recorded = allotments[instruction];
        if (recorded.holder != address(0)) {
            require(recorded.holder == holder && recorded.units == units, "Instruction conflicts");
            return;
        }

        require(units <= cap - totalIssued, "Issue cap exceeded");
        allotments[instruction] = Allotment(holder, units);
        balanceOf[holder] += units;
        totalIssued += units;
        emit SharesIssued(instruction, holder, units);
    }

    function move(bytes32 instruction, address from, address to, uint256 units) external {
        require(msg.sender == registrar, "Only the registrar may transfer");
        require(instruction != bytes32(0) && from != address(0) && to != address(0) && from != to && units > 0, "Invalid transfer");
        bytes32 digest = keccak256(abi.encode("transfer", from, to, units));
        if (operations[instruction] == digest) return;
        require(operations[instruction] == bytes32(0) && allotments[instruction].holder == address(0), "Instruction conflicts");
        require(balanceOf[from] >= units, "Insufficient units");
        transfers[instruction] = Transfer(from, to, units);
        operations[instruction] = digest; balanceOf[from] -= units; balanceOf[to] += units;
        emit TransferRecorded(instruction, from, to, units);
    }

    function correctTransfer(bytes32 instruction, bytes32 original) external {
        require(msg.sender == registrar, "Only the registrar may correct");
        bytes32 digest = keccak256(abi.encode("transfer correction", original));
        if (operations[instruction] == digest) return;
        Transfer storage prior = transfers[original];
        require(prior.units > 0 && !corrected[original], "Unknown or corrected transfer");
        require(instruction != bytes32(0) && operations[instruction] == bytes32(0) && allotments[instruction].holder == address(0), "Instruction conflicts");
        require(balanceOf[prior.to] >= prior.units, "Insufficient units");
        corrected[original] = true; operations[instruction] = digest;
        balanceOf[prior.to] -= prior.units; balanceOf[prior.from] += prior.units;
        emit TransferRecorded(instruction, prior.to, prior.from, prior.units);
        emit TransferCorrected(instruction, original);
    }

    function correctIssue(bytes32 instruction, bytes32 original, uint256 replacement) external {
        require(msg.sender == registrar, "Only the registrar may correct");
        bytes32 digest = keccak256(abi.encode("correction", original, replacement));
        if (operations[instruction] == digest) return;
        Allotment storage prior = allotments[original];
        require(instruction != bytes32(0) && original != instruction && prior.holder != address(0) && !corrected[original], "Unknown or corrected instruction");
        require(operations[instruction] == bytes32(0) && allotments[instruction].holder == address(0), "Instruction conflicts");
        if (replacement > prior.units) {
            uint256 extra = replacement - prior.units;
            require(extra <= cap - totalIssued, "Issue cap exceeded");
            totalIssued += extra; balanceOf[prior.holder] += extra;
        } else {
            uint256 excess = prior.units - replacement;
            require(excess <= balanceOf[prior.holder], "Insufficient units");
            totalIssued -= excess; balanceOf[prior.holder] -= excess;
        }
        corrected[original] = true; operations[instruction] = digest;
        allotments[instruction] = Allotment(prior.holder, replacement);
        emit IssueCorrected(instruction, original, prior.units, replacement);
    }
}
