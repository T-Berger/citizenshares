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
    event SharesIssued(bytes32 indexed instruction, address indexed holder, uint256 units);

    constructor(address registrar_, uint256 cap_) {
        require(registrar_ != address(0) && cap_ > 0, "Invalid register configuration");
        registrar = registrar_;
        cap = cap_;
    }

    function issue(bytes32 instruction, address holder, uint256 units) external {
        require(msg.sender == registrar, "Only the registrar may issue");
        require(instruction != bytes32(0) && holder != address(0) && units > 0, "Invalid allotment");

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
}
