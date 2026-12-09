# Zenith Pay Information Security Policy

*Synthetic policy generated for testing PolicyLens. Zenith Pay does not exist.*

## 1. Purpose and Scope

This document describes how the Company protects its systems and data. It applies to employees, contractors and vendors who work with Company systems.

## 2. Data Flow Monitoring

The Company monitors and logs all account data flows across systems and networks, ensuring visibility into data movement. These logs are reviewed and updated as needed upon any changes to the environment.

## 3. Secure Audit Log Access

Audit logs are accessible only to authorized personnel. System administrators are the only users who can write to the audit log files. No user can delete, edit, print, export, or in any way modify the audit logs.

## 4. Vulnerability Management Plan

The Company identifies external and internal vulnerabilities as high-risk or critical and resolves them accordingly. Regular scans are conducted by qualified personnel for these high-risk and critical vulnerabilities. Ensuring organizational independence of the tester is maintained to guarantee thorough and unbiased testing.

## 5. Network Security Monitoring

The Network Operations team monitors for covert communication channels used by malware to establish hidden connections. They regularly review network traffic logs and implement additional security tools to detect and block such activities. Employees are trained to recognize suspicious network activity and report any anomalies to the Security Incident Response Team.

## 6. Security Policy Establishment

The Company establishes, publishes, and maintains its comprehensive information security policy. This policy is disseminated to relevant personnel, vendors, and business partners to ensure all parties are aware of and adhere to the security measures outlined.

## 7. Service Security Management

The Company ensures only necessary services, protocols, daemons, and functions are enabled on system components. Unnecessary services and protocols are disabled to maintain security.

Insecure services, protocols, or daemons are identified by the Information Security Team. Business justification for their presence is documented, ensuring their continued use aligns with organizational needs. Additional security features are then documented and implemented to mitigate risks associated with their use. This process helps in reducing the risk of exploitation through insecure services, protocols, or daemons.

## 8. Data Encryption and Monitoring

Sensitive Authentication Data (SAD) is encrypted after authorization and rendered unrecoverable upon completion of the authorization process. No unauthorized storage of SAD occurs, and the encryption method used is secure and compliant. Authorization processes are monitored to ensure proper handling of SAD.

## 9. Security for Cardholder Data

Security policies for protecting cardholder data with strong cryptography during transmission over open, public networks are documented.

## 10. Data Encryption Policy

The Company uses strong encryption methods for all data containing Personal Account Number (PAN) during transmission to ensure its security. PAN is not transmitted using insecure technologies such as unencrypted email or public Wi-Fi networks.

## 11. Security Responsibilities Defined

The Company assigns responsibilities for defining and understanding processes and mechanisms for secure systems and software development to designated personnel. These responsibilities are clearly understood and communicated to all relevant employees.

## 12. Environment Segregation Policy

The Company ensures that all pre-production environments are securely isolated from production environments to maintain data integrity and security.

The Company ensures that distinct roles and functions are maintained between production and pre-production environments to promote accountability and security.

## 13. Security Lifecycle Management

User identification and related accounts for the Company are strictly managed throughout their lifecycle. Unique authentication factors are used for each customer premises to ensure security. Remote access to customer premises by service providers is strictly controlled and monitored. Unauthorized access to customer systems is prevented through stringent access controls.

Upon detection of a user session idle time exceeding 15 minutes, the system automatically requires re-authentication to maintain security.

## 14. Security Posture Updates

The Company conducts periodic security posture analyses and dynamically adjusts user and administrator access in real-time to ensure optimal security.

Before making any changes to authentication factors, authorized personnel must obtain approval from a supervisor and document the change process.

## 15. Enhanced Authentication Security

The Company implements measures to prevent replay attacks in the MFA system. Regular audits are conducted to ensure no bypass occurs for administrative users without a documented and authorized exception. At least two different types of authentication factors are used to enhance security.

## 16. Data Backup Security

Physical security measures are in place to ensure that media containing cardholder data is stored in secure locations, preventing unauthorized access and theft.

The Company securely stores backups of media containing cardholder data in secure facilities. Containment measures are implemented to ensure these backups are not accessed or disclosed without proper authorization. Physical security measures are in place to protect these backups from unauthorized personnel. Access controls are enforced to restrict who can view or modify the backups. Data destruction procedures are followed to ensure that backups are securely disposed of when no longer needed. Audit trails are maintained to track the handling of backups and ensure compliance with security policies.

The management of the Company ensures that all media containing cardholder data, whether within or outside the facility, is handled with strict oversight and security measures.

## 17. POI Device Security Policy

The Company maintains a list of all POI devices. Periodically, these devices are inspected for any signs of tampering or unauthorized substitution. Personnel are trained to recognize and report any suspicious behavior related to POI devices. Measures are taken to ensure that POI devices are not tampered with. Efforts are also made to prevent unauthorized substitution of POI devices. Any detected instances of tampering or substitution are reported immediately.
