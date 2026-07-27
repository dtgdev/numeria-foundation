import StudioApplication from "./StudioApplication";
import { AuthProvider, StudioProvider } from "./state";

export default function App() {
  return (
    <AuthProvider>
      <StudioProvider>
        <StudioApplication />
      </StudioProvider>
    </AuthProvider>
  );
}
