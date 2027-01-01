import { passwordStrength } from './portalModel'

export default function PasswordMeter({ value }: { value: string }) {
  const strength = passwordStrength(value)
  return <div className="password-meter"><progress aria-label="Password length and variety" max={4} value={strength.level} /><span>{strength.label}. Use a unique passphrase.</span></div>
}
